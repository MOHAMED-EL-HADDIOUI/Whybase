"""Contradiction detection module for identifying conflicting decisions.

Fixes applied here:
- AI-01: candidate pairs come from a semantic-similarity prefilter
  (``vector_store.find_related_decisions`` / ``search_similar`` with
  ``config.contradiction_similarity_prefilter``) instead of a full O(n^2)
  sweep; already-checked pairs are cached in the state store so re-runs
  only examine new decisions; pair checks run concurrently.
- AI-02/AI-04/AI-06: shared ``invoke_with_retry`` + ``extract_json`` give
  robust JSON parsing, backoff retries, timeout and token tracking.
- AI-08/AI-09: confidence threshold is ``config.contradiction_confidence_threshold``.
- AI-10/AI-12: prompts live in ``processing.prompts``; severity is a typed
  ``ContradictionSeverity`` enum with tolerant coercion of LLM output.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from config import config
from models.decision import (
    Contradiction,
    ContradictionSeverity,
    Decision,
    SourceType,
)
from processing.llm_utils import extract_json, invoke_with_retry
from processing.prompts import (
    CONTRADICTION_DETECTION_HUMAN,
    CONTRADICTION_DETECTION_SYSTEM,
    get_prompt_version,
)
from storage.state_store import state_store
from storage.vector_store import vector_store

logger = logging.getLogger(__name__)

# Persistent pair cache (AI-01): pairs whose LLM verdict is already known.
PAIR_CACHE_NAMESPACE = "cont_pairs"
# How many semantic neighbors to pull per decision during candidate selection.
CANDIDATES_PER_DECISION = 20


def _parse_created_at(value: Any) -> datetime:
    """Parse a stored created_at timestamp; tolerate naive/aware formats."""
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)


class ContradictionDetector:
    """Detects contradictions between decisions using LLM reasoning."""

    def __init__(self):
        # Get LLM configuration from config (supports custom base_url)
        llm_config = config.llm_client_config

        # AI-15: no-key degradation — with no real API key, constructing
        # ChatOpenAI fails validation and would crash the module singleton
        # at import time. Leave the chain unset and fail at call time where
        # callers report a clear "LLM unavailable" error instead.
        self.llm_available = config.llm_available
        if self.llm_available:
            self.llm = ChatOpenAI(
                model=config.openai_model,
                temperature=0.0,  # Deterministic for contradiction detection
                timeout=config.llm_timeout_seconds,  # AI-04: per-call timeout
                max_retries=0,  # retries handled by invoke_with_retry
                **llm_config
            )
        else:
            self.llm = None

        self.prompt = ChatPromptTemplate.from_messages([
            ("system", CONTRADICTION_DETECTION_SYSTEM),
            ("human", CONTRADICTION_DETECTION_HUMAN),
        ])

        self.chain = (self.prompt | self.llm) if self.llm else None

        # Bounded concurrency for pair checks (AI-01)
        self._semaphore = asyncio.Semaphore(max(1, config.llm_concurrency))

        self.prompt_version = get_prompt_version("contradiction_detection")

    def _generate_contradiction_id(self, decision_1_id: str, decision_2_id: str) -> str:
        """Generate a unique ID for a contradiction."""
        # Sort IDs to ensure consistent ordering
        ids = sorted([decision_1_id, decision_2_id])
        content = f"{ids[0]}:{ids[1]}"
        hash_val = uuid.uuid5(uuid.NAMESPACE_DNS, content).hex[:12]
        return f"cont_{hash_val}"

    @staticmethod
    def _pair_key(decision_1_id: str, decision_2_id: str) -> str:
        """Order-independent cache key for a decision pair."""
        ids = sorted([decision_1_id, decision_2_id])
        return f"{ids[0]}|{ids[1]}"

    # ------------------------------------------------------------ parsing --

    def _parse_llm_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """Parse the LLM verdict JSON (AI-02: robust extraction).

        Returns None when the response is unparseable. ``check_contradiction``
        treats that as a failure (propagates, so the pair is retried on the
        next run and NOT cached as "no conflict").
        """
        data = extract_json(response_text)
        if isinstance(data, dict):
            return data
        return None

    # -------------------------------------------------------------- cache --

    def _load_pair_cache(self) -> Dict[str, Dict[str, Any]]:
        cached = state_store.get_namespace(PAIR_CACHE_NAMESPACE)
        result: Dict[str, Dict[str, Any]] = {}
        for key, raw in cached.items():
            try:
                result[key] = json.loads(raw)
            except Exception:
                continue
        return result

    def _remember_pair(self, pair_key: str, contradiction_id: Optional[str]) -> None:
        try:
            state_store.set_kv(
                PAIR_CACHE_NAMESPACE,
                pair_key,
                json.dumps({"cont": contradiction_id}),
            )
        except Exception as e:
            logger.warning(f"Could not persist contradiction pair cache: {e}")

    def _candidate_pairs(
        self, decisions_by_id: Dict[str, Decision]
    ) -> Set[Tuple[str, str]]:
        """Select plausible contradiction pairs via semantic similarity (AI-01).

        Decisions that are dissimilar in embedding space cannot plausibly be
        about the same topic, so they are never sent to the LLM.
        """
        threshold = config.contradiction_similarity_prefilter
        pairs: Set[Tuple[str, str]] = set()

        for decision in decisions_by_id.values():
            neighbors = vector_store.find_related_decisions(
                decision, n_results=CANDIDATES_PER_DECISION
            )
            for neighbor in neighbors:
                nid = neighbor.get("id")
                if not nid or nid == decision.id or nid not in decisions_by_id:
                    continue
                if neighbor.get("similarity", 0.0) < threshold:
                    continue
                pairs.add((decision.id, nid))

        return pairs

    # -------------------------------------------------------------- check --

    async def check_contradiction(
        self,
        decision_1: Decision,
        decision_2: Decision
    ) -> Optional[Contradiction]:
        """Check if two decisions contradict each other."""
        # Skip if same decision
        if decision_1.id == decision_2.id:
            return None

        inputs = {
            "title1": decision_1.title,
            "desc1": decision_1.description,
            "rationale1": decision_1.rationale,
            "type1": decision_1.decision_type.value,
            "date1": decision_1.created_at.isoformat(),
            "title2": decision_2.title,
            "desc2": decision_2.description,
            "rationale2": decision_2.rationale,
            "type2": decision_2.decision_type.value,
            "date2": decision_2.created_at.isoformat(),
        }

        # AI-05: transient failures propagate so batch callers can count them
        response = await invoke_with_retry(
            self.chain, inputs, component="contradiction_detection"
        )

        response_text = response.content if hasattr(response, "content") else str(response)
        result = self._parse_llm_response(response_text)
        if result is None:
            # Unparseable verdicts are a failure, not "no conflict" — raising
            # keeps the pair out of the cache so it is retried next run.
            raise ValueError(f"Unparseable contradiction verdict for "
                             f"{decision_1.id}/{decision_2.id}: {response_text[:200]!r}")

        # Check if contradiction was detected
        if not result.get("has_contradiction", False):
            return None

        # Check confidence threshold (AI-09: env-tunable, not hardcoded)
        try:
            confidence = float(result.get("confidence_score", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        if confidence < config.contradiction_confidence_threshold:
            logger.debug(
                f"Low confidence contradiction detected between "
                f"{decision_1.id} and {decision_2.id}"
            )
            return None

        # Create Contradiction object (AI-12: typed severity with coercion)
        contradiction = Contradiction(
            id=self._generate_contradiction_id(decision_1.id, decision_2.id),
            decision_1_id=decision_1.id,
            decision_2_id=decision_2.id,
            conflict_description=result.get("conflict_description", ""),
            conflict_type=result.get("conflict_type") or "unknown",
            severity=ContradictionSeverity.coerce(result.get("severity")),
            confidence_score=min(max(confidence, 0.0), 1.0),
            prompt_version=self.prompt_version,  # AI-10: provenance
        )

        logger.info(
            f"Detected {contradiction.severity.value} contradiction between "
            f"{decision_1.id} and {decision_2.id}: {contradiction.conflict_description}"
        )

        return contradiction

    # ------------------------------------------------------- store loading --

    @staticmethod
    def _hydrate_decision(dec_data: Dict[str, Any]) -> Optional[Decision]:
        """Rebuild a minimal Decision from a vector-store record."""
        metadata = vector_store.hydrate_metadata(dec_data.get("metadata", {}))
        try:
            source_type = SourceType(metadata.get("source_type") or "document")
        except ValueError:
            source_type = SourceType.DOCUMENT
        try:
            return Decision(
                id=metadata.get("id", ""),
                title=metadata.get("title", ""),
                description=metadata.get("description", ""),
                rationale=metadata.get("rationale", ""),
                context=metadata.get("context", ""),
                source_type=source_type,
                source_id=metadata.get("source_id", ""),
                source_text=metadata.get("source_text", ""),
                confidence_score=metadata.get("confidence_score", 0.0),
                created_at=_parse_created_at(metadata.get("created_at")),
            )
        except Exception as e:
            logger.error(f"Error hydrating decision for contradiction check: {e}")
            return None

    async def _check_pairs(
        self,
        pairs: Set[Tuple[str, str]],
        decisions_by_id: Dict[str, Decision],
        pair_cache: Dict[str, Dict[str, Any]],
    ) -> List[Contradiction]:
        """LLM-check a set of pairs concurrently, honoring the pair cache."""
        to_check: List[Tuple[str, str]] = []
        for a, b in pairs:
            key = self._pair_key(a, b)
            if key in pair_cache:
                continue  # verdict already known from a previous run
            to_check.append((a, b))

        logger.info(
            f"Contradiction candidates: {len(pairs)} pairs, "
            f"{len(to_check)} new after cache"
        )
        if not to_check:
            return []

        async def _check_one(a_id: str, b_id: str):
            key = self._pair_key(a_id, b_id)
            async with self._semaphore:
                try:
                    contradiction = await self.check_contradiction(
                        decisions_by_id[a_id], decisions_by_id[b_id]
                    )
                except Exception as e:
                    logger.error(
                        f"Contradiction check failed for {a_id}/{b_id}: {e}"
                    )
                    return None
            # Cache every verdict that was reached (AI-01): a "no conflict"
            # result is just as final as a contradiction. Failed pairs are
            # NOT cached so they get retried on the next run.
            self._remember_pair(key, contradiction.id if contradiction else None)
            return contradiction

        results = await asyncio.gather(
            *[_check_one(a, b) for a, b in to_check]
        )
        return [c for c in results if c is not None]

    # ------------------------------------------------------------ public ---

    async def check_decision_against_all(
        self,
        new_decision: Decision
    ) -> List[Contradiction]:
        """Check a new decision against semantically similar existing ones."""
        pair_cache = self._load_pair_cache()

        neighbors = vector_store.find_related_decisions(
            new_decision, n_results=CANDIDATES_PER_DECISION
        )
        threshold = config.contradiction_similarity_prefilter

        decisions_by_id: Dict[str, Decision] = {new_decision.id: new_decision}
        pairs: Set[Tuple[str, str]] = set()
        for neighbor in neighbors:
            nid = neighbor.get("id")
            if not nid or nid == new_decision.id:
                continue
            if neighbor.get("similarity", 0.0) < threshold:
                continue
            record = vector_store.get_decision(nid)
            if not record:
                continue
            decision = self._hydrate_decision(record)
            if decision:
                decisions_by_id[nid] = decision
                pairs.add((new_decision.id, nid))

        contradictions = await self._check_pairs(pairs, decisions_by_id, pair_cache)

        if contradictions:
            logger.warning(
                f"Found {len(contradictions)} contradictions for decision {new_decision.id}"
            )

        return contradictions

    async def run_periodic_check(self) -> List[Contradiction]:
        """Run incremental contradiction detection across all decisions.

        Candidate pairs come from the similarity prefilter and the persistent
        pair cache (AI-01), so a re-run only LLM-checks decisions added or
        re-embedded since the last run.
        """
        decisions_data = vector_store.get_all_decisions(limit=10000)

        decisions_by_id: Dict[str, Decision] = {}
        for dec_data in decisions_data:
            decision = self._hydrate_decision(dec_data)
            if decision and decision.id:
                decisions_by_id[decision.id] = decision

        if len(decisions_by_id) < 2:
            return []

        pairs = self._candidate_pairs(decisions_by_id)
        pair_cache = self._load_pair_cache()
        contradictions = await self._check_pairs(pairs, decisions_by_id, pair_cache)

        logger.info(
            f"Periodic check found {len(contradictions)} new contradictions "
            f"({len(decisions_by_id)} decisions, prompt v{self.prompt_version})"
        )
        return contradictions


# Global detector instance
detector = ContradictionDetector()
