"""Decision extraction using LLM to identify decisions from text.

Fixes applied here:
- AI-02: structured output via ``PydanticOutputParser`` with a tolerant
  fallback (``extract_json``) and a parser-repair retry pass, instead of
  brittle ``find('{')/rfind('}')`` slicing.
- AI-03: long documents are chunked at paragraph boundaries before being
  sent to the LLM (``config.extraction_chunk_chars``).
- AI-04: exponential-backoff retries and per-call timeout via
  ``invoke_with_retry``.
- AI-05: failures are logged with detail and surfaced in logs/counters
  instead of silently returning ``[]``.
- AI-10: prompt templates live in ``processing.prompts`` and the prompt
  version is stamped onto every extracted decision.
- AI-11: batch extraction runs concurrently with a bounded semaphore.
- AI-14: stored source excerpts are PII-redacted.
"""

import asyncio
import hashlib
import logging
from typing import Any, Dict, List, Optional

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config import config
from models.decision import Decision, DecisionStatus, DecisionType, Document
from processing.llm_utils import (
    chunk_text,
    extract_json,
    invoke_with_retry,
    redact_pii,
)
from processing.prompts import (
    DECISION_EXTRACTION_HUMAN,
    DECISION_EXTRACTION_SYSTEM,
    get_prompt_version,
)

logger = logging.getLogger(__name__)


class DecisionExtraction(BaseModel):
    """Schema for LLM decision extraction output."""

    decisions: List[dict] = Field(
        ...,
        description="List of decisions found in the text"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "decisions": [
                    {
                        "title": "Use PostgreSQL for new microservice",
                        "description": "The team decided to use PostgreSQL instead of MongoDB for the new user service",
                        "rationale": "PostgreSQL provides better ACID compliance and the team has more experience with it",
                        "context": "Discussion about database choice for the new user authentication service",
                        "decision_type": "technical",
                        "status": "active",
                        "decision_makers": ["Alice", "Bob"],
                        "confidence_score": 0.95,
                        "tags": ["database", "architecture"]
                    }
                ]
            }
        }


class DecisionExtractor:
    """Extracts structured decisions from unstructured text using LLM."""

    def __init__(self):
        # Get LLM configuration from config
        llm_config = config.llm_client_config

        # AI-15: no-key degradation — with no real API key, constructing
        # ChatOpenAI fails validation and would crash the module singleton
        # at import time. Leave the chain unset and fail at call time where
        # callers report a clear "LLM unavailable" error instead.
        self.llm_available = config.llm_available
        if self.llm_available:
            self.llm = ChatOpenAI(
                model=config.openai_model,
                temperature=0.1,  # Low temperature for consistent extraction
                timeout=config.llm_timeout_seconds,  # AI-04: per-call timeout
                max_retries=0,  # retries handled by invoke_with_retry (backoff + tracking)
                **llm_config
            )
        else:
            self.llm = None

        self.parser = PydanticOutputParser(pydantic_object=DecisionExtraction)

        self.prompt = ChatPromptTemplate.from_messages([
            ("system", DECISION_EXTRACTION_SYSTEM + "\n\n{format_instructions}"),
            ("human", DECISION_EXTRACTION_HUMAN),
        ])

        self.chain = (self.prompt | self.llm) if self.llm else None

        # Repair prompt used when the first response fails structured parsing
        self.repair_prompt = ChatPromptTemplate.from_messages([
            ("system", "You output strictly valid JSON. No markdown, no commentary."),
            ("human",
             "Your previous response was not valid JSON matching the required schema.\n"
             "Original request output:\n---\n{response}\n---\n\n"
             "Re-emit the same content as valid JSON only.\n\n{format_instructions}"),
        ])
        self.repair_chain = (self.repair_prompt | self.llm) if self.llm else None

        # Bounded concurrency for batch extraction (AI-11)
        self._semaphore = asyncio.Semaphore(max(1, config.llm_concurrency))

        self.prompt_version = get_prompt_version("decision_extraction")

    def _generate_decision_id(self, source_id: str, title: str) -> str:
        """Generate a unique ID for a decision."""
        content = f"{source_id}:{title}"
        hash_val = hashlib.md5(content.encode()).hexdigest()[:12]
        return f"dec_{hash_val}"

    # ------------------------------------------------------------- parsing --

    def _parse_response_text(self, response_text: str) -> List[dict]:
        """Parse an LLM response into a list of raw decision dicts.

        Order of attempts (AI-02):
        1. PydanticOutputParser (validates against DecisionExtraction)
        2. Tolerant JSON extraction (fences / prose / nested JSON)
        """
        try:
            parsed = self.parser.parse(response_text)
            return parsed.decisions
        except Exception:
            pass

        data = extract_json(response_text)
        if isinstance(data, dict):
            decisions = data.get("decisions", [])
            if isinstance(decisions, list):
                return [d for d in decisions if isinstance(d, dict)]
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict)]
        return []

    async def _invoke_llm_for_text(self, text: str) -> List[dict]:
        """Run extraction on one chunk, with retry + parser-repair pass."""
        try:
            response = await invoke_with_retry(
                self.chain,
                {
                    "text": text,
                    "format_instructions": self.parser.get_format_instructions(),
                },
                component="decision_extraction",
            )
        except Exception as e:
            # AI-05: surface the failure loudly instead of silently skipping
            logger.error(f"LLM extraction call failed after retries: {e}")
            raise

        response_text = response.content if hasattr(response, "content") else str(response)
        decisions = self._parse_response_text(response_text)

        if not decisions and response_text.strip():
            # Parser-repair retry: ask the model to fix its own output
            logger.warning("Unparseable extraction response - attempting repair pass")
            try:
                repair_response = await invoke_with_retry(
                    self.repair_chain,
                    {
                        "response": response_text[:4000],
                        "format_instructions": self.parser.get_format_instructions(),
                    },
                    component="decision_extraction",
                )
                repair_text = (
                    repair_response.content
                    if hasattr(repair_response, "content")
                    else str(repair_response)
                )
                decisions = self._parse_response_text(repair_text)
            except Exception as e:
                logger.error(f"Extraction repair pass failed: {e}")

        return decisions

    # ----------------------------------------------------------- decisions --

    def _build_decision(
        self, dec: Dict[str, Any], document: Document, source_text: str
    ) -> Optional[Decision]:
        """Convert one raw LLM decision dict into a validated Decision."""
        confidence = dec.get("confidence_score", 0.0)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.0

        # Skip low-confidence decisions
        if confidence < config.decision_confidence_threshold:
            logger.debug(f"Skipping low-confidence decision: {dec.get('title')}")
            return None

        try:
            decision_type = DecisionType(dec.get("decision_type", "other"))
        except ValueError:
            decision_type = DecisionType.OTHER

        try:
            status = DecisionStatus(dec.get("status", "active"))
        except ValueError:
            status = DecisionStatus.ACTIVE

        decision_id = self._generate_decision_id(document.id, dec.get("title", "")[:50])

        return Decision(
            id=decision_id,
            title=dec.get("title", "")[:200],  # Limit length
            description=dec.get("description", "")[:1000],
            rationale=dec.get("rationale", "")[:1000],
            context=dec.get("context", "")[:1000],
            decision_type=decision_type,
            status=status,
            decision_makers=[str(m) for m in dec.get("decision_makers", []) if m],
            source_type=document.source_type,
            source_id=document.id,
            source_url=document.metadata.get("url"),
            source_text=redact_pii(source_text[:2000]),  # AI-14: redact PII
            confidence_score=min(max(confidence, 0.0), 1.0),
            tags=[str(t) for t in dec.get("tags", []) if t],
            prompt_version=self.prompt_version,  # AI-10: provenance
        )

    async def _extract_from_chunk(
        self, chunk: str, document: Document, chunk_index: int, total_chunks: int
    ) -> List[Decision]:
        """Extract decisions from a single chunk (runs under the semaphore)."""
        async with self._semaphore:
            raw_decisions = await self._invoke_llm_for_text(chunk)

        decisions: List[Decision] = []
        for dec in raw_decisions:
            try:
                decision = self._build_decision(dec, document, source_text=chunk)
            except Exception as e:
                logger.error(
                    f"Skipping malformed decision from document {document.id} "
                    f"chunk {chunk_index + 1}/{total_chunks}: {e}"
                )
                continue
            if decision:
                decisions.append(decision)
        return decisions

    async def extract_decisions(self, document: Document) -> List[Decision]:
        """Extract decisions from a document (chunked when long — AI-03)."""
        chunks = chunk_text(document.content)
        if not chunks:
            logger.warning(f"Document {document.id} has no extractable content")
            return []

        try:
            if len(chunks) == 1:
                results = [await self._extract_from_chunk(chunks[0], document, 0, 1)]
            else:
                logger.info(
                    f"Document {document.id} split into {len(chunks)} chunks for extraction"
                )
                results = await asyncio.gather(
                    *[
                        self._extract_from_chunk(chunk, document, i, len(chunks))
                        for i, chunk in enumerate(chunks)
                    ],
                    return_exceptions=False,
                )
        except Exception as e:
            # AI-05: log with full context; callers see the failure too
            logger.error(
                f"Error extracting decisions from document {document.id} "
                f"(source_type={document.source_type}): {e}"
            )
            raise

        # Deduplicate identical decisions that span chunk boundaries
        seen = set()
        decisions: List[Decision] = []
        for chunk_decisions in results:
            for decision in chunk_decisions:
                if decision.id in seen:
                    continue
                seen.add(decision.id)
                decisions.append(decision)

        logger.info(
            f"Extracted {len(decisions)} decisions from document {document.id} "
            f"({len(chunks)} chunk(s), prompt v{self.prompt_version})"
        )
        return decisions

    async def extract_decisions_batch(self, documents: List[Document]) -> List[Decision]:
        """Extract decisions from multiple documents concurrently (AI-11)."""
        results = await asyncio.gather(
            *[self.extract_decisions(doc) for doc in documents],
            return_exceptions=True,
        )

        all_decisions: List[Decision] = []
        failed = 0
        for doc, result in zip(documents, results):
            if isinstance(result, Exception):
                failed += 1
                logger.error(f"Batch extraction failed for document {doc.id}: {result}")
                continue
            all_decisions.extend(result)

        if failed:
            logger.warning(
                f"Batch extraction: {failed}/{len(documents)} documents failed; "
                f"extracted {len(all_decisions)} decisions from the rest"
            )
        else:
            logger.info(
                f"Extracted {len(all_decisions)} total decisions from "
                f"{len(documents)} documents"
            )
        return all_decisions


# Global extractor instance
extractor = DecisionExtractor()
