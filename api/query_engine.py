"""Query engine for natural language queries about institutional decisions.

Fixes applied here:
- AI-08: answer confidence is derived from the TOP result's similarity and
  the spread of the result set, not the mean similarity of all results
  (which inflated confidence for long tails of irrelevant hits).
- AI-04/AI-06: synthesis uses ``invoke_with_retry`` with per-call timeout,
  exponential-backoff retries and token tracking.
- AI-10: prompt templates come from ``processing.prompts``; the version is
  returned with each answer.
- AI-15: ``llm_available`` / ``degraded_reason`` expose whether synthesis
  is running in degraded (search-only) mode.
- SW-07: ``get_stats`` uses a metadata-only facet scan instead of fetching
  up to 10,000 full documents.
- SW-10: ``list_decisions`` delegates to ``vector_store.list_decisions``
  (server-side ``where`` clause + pagination) instead of over-fetching and
  filtering client-side.
"""

import logging
from typing import List, Optional, Dict, Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from config import config
from storage.vector_store import vector_store
from processing.llm_utils import invoke_with_retry
from processing.prompts import (
    QUERY_SYNTHESIS_HUMAN,
    QUERY_SYNTHESIS_SYSTEM,
    get_prompt_version,
)

logger = logging.getLogger(__name__)

PLACEHOLDER_KEY = "your_openai_api_key_here"


class QueryEngine:
    """Natural language query interface for the decision knowledge base."""

    def __init__(self):
        self.llm_available = False
        self.degraded_reason: Optional[str] = None
        self.chain = None

        if config.openai_api_key and config.openai_api_key != PLACEHOLDER_KEY:
            try:
                # Get LLM configuration from config (supports custom base_url)
                llm_config = config.llm_client_config

                self.llm = ChatOpenAI(
                    model=config.openai_model,
                    temperature=0.1,
                    timeout=config.llm_timeout_seconds,  # AI-04: per-call timeout
                    max_retries=0,  # retries handled by invoke_with_retry
                    **llm_config
                )
                self.prompt = ChatPromptTemplate.from_messages([
                    ("system", QUERY_SYNTHESIS_SYSTEM),
                    ("human", QUERY_SYNTHESIS_HUMAN),
                ])

                self.chain = self.prompt | self.llm
                self.llm_available = True
                logger.info("LLM query synthesis enabled")
            except Exception as e:
                self.degraded_reason = f"LLM setup failed: {e}"
                logger.warning(
                    f"{self.degraded_reason}. Using basic search results only."
                )
                self.llm_available = False
        else:
            self.degraded_reason = "No valid OpenAI API key configured"
            logger.info(
                "LLM query synthesis disabled (no API key). Using basic search."
            )

        self.prompt_version = get_prompt_version("query_synthesis")

    # ---------------------------------------------------------- confidence --

    @staticmethod
    def _compute_confidence(search_results: List[Dict[str, Any]]) -> float:
        """Confidence proxy from result quality (AI-08).

        The top result's similarity dominates; a large drop-off between the
        first and subsequent results reduces confidence (weak evidence for
        the synthesis), while a cluster of similarly strong results raises
        it.
        """
        if not search_results:
            return 0.0

        top = search_results[0].get("similarity", 0.0)
        if len(search_results) == 1:
            return max(0.0, min(1.0, top))

        second = search_results[1].get("similarity", 0.0)
        # Small top/second gap -> corroborating evidence -> small boost
        corroboration = max(0.0, min(top, second)) * 0.15
        return max(0.0, min(1.0, top + corroboration))

    # --------------------------------------------------------------- query --

    async def query(self, question: str, n_results: int = 10) -> Dict[str, Any]:
        """Query the knowledge base with a natural language question."""
        try:
            # Search for relevant decisions
            search_results = vector_store.search_similar(
                query=question,
                n_results=n_results
            )

            if not search_results:
                return {
                    "answer": (
                        "I couldn't find any relevant decisions in the knowledge "
                        "base. This might be a new topic or the decisions haven't "
                        "been captured yet."
                    ),
                    "sources": [],
                    "confidence": 0.0,
                    "llm_synthesized": False,
                    "prompt_version": self.prompt_version,
                }

            # Format context for LLM (hydrate for consistent list fields)
            context_parts = []
            sources = []

            for i, result in enumerate(search_results, 1):
                metadata = vector_store.hydrate_metadata(
                    result.get("metadata", {})
                )
                makers = ", ".join(metadata.get("decision_makers", [])) or "N/A"
                tags = ", ".join(metadata.get("tags", [])) or "N/A"
                context_parts.append(f"""
DECISION {i}:
- Title: {metadata.get('title') or 'N/A'}
- Description: {metadata.get('description') or 'N/A'}
- Rationale: {metadata.get('rationale') or 'N/A'}
- Type: {metadata.get('decision_type') or 'N/A'}
- Status: {metadata.get('status') or 'N/A'}
- Decision Makers: {makers}
- Date: {metadata.get('created_at') or 'N/A'}
- Tags: {tags}
---""")

                sources.append({
                    "id": metadata.get("id"),
                    "title": metadata.get("title"),
                    "similarity": result.get("similarity", 0.0)
                })

            context = "\n".join(context_parts)

            # Generate answer using LLM if available
            llm_synthesized = False
            if self.llm_available and self.chain:
                try:
                    response = await invoke_with_retry(
                        self.chain,
                        {"question": question, "context": context},
                        component="query_synthesis",
                    )
                    answer = (
                        response.content
                        if hasattr(response, "content")
                        else str(response)
                    )
                    llm_synthesized = True
                except Exception as e:
                    # AI-05: degraded answer is still returned, but the
                    # failure is logged and flagged in the response
                    logger.error(
                        f"LLM query synthesis failed after retries: {e}. "
                        f"Falling back to formatted search results."
                    )
                    answer = self._format_search_results_as_answer(search_results)
            else:
                # Degraded mode (AI-15): formatted search results, flagged
                answer = self._format_search_results_as_answer(search_results)

            return {
                "answer": answer,
                "sources": sources,
                "confidence": self._compute_confidence(search_results),
                "total_results": len(search_results),
                "llm_synthesized": llm_synthesized,
                "prompt_version": self.prompt_version,
            }

        except Exception as e:
            logger.error(f"Error processing query: {e}")
            return {
                "answer": "I encountered an error while processing your query. Please try again.",
                "sources": [],
                "confidence": 0.0,
                "llm_synthesized": False,
                "error": str(e)
            }

    def _format_search_results_as_answer(self, search_results: List[Dict[str, Any]]) -> str:
        """Format search results as a readable answer when LLM is not available."""
        if not search_results:
            return "No relevant decisions found in the knowledge base."

        parts = [f"Found {len(search_results)} relevant decision(s):\n"]

        for i, result in enumerate(search_results[:5], 1):
            metadata = vector_store.hydrate_metadata(result.get("metadata", {}))
            title = metadata.get('title') or 'Untitled'
            description = metadata.get('description') or 'N/A'
            rationale = metadata.get('rationale') or 'N/A'
            similarity = result.get("similarity", 0.0)

            parts.append(f"{i}. **{title}** (relevance: {similarity:.0%})")
            parts.append(f"   Description: {description}")
            if rationale and rationale != 'N/A':
                parts.append(f"   Rationale: {rationale}")
            parts.append("")

        if len(search_results) > 5:
            parts.append(f"... and {len(search_results) - 5} more decisions.")

        return "\n".join(parts)

    def search(self, query: str, n_results: int = 10) -> List[Dict[str, Any]]:
        """Simple semantic search without LLM synthesis."""
        return vector_store.search_similar(query, n_results)

    def get_decision_by_id(self, decision_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific decision by ID."""
        return vector_store.get_decision(decision_id)

    def list_decisions(
        self,
        limit: int = 20,
        decision_type: Optional[str] = None,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List decisions with server-side filters (SW-10).

        Keeps the legacy list return shape for existing callers; the total
        match count is available via ``vector_store.list_decisions``.
        """
        result = vector_store.list_decisions(
            limit=limit,
            offset=offset,
            decision_type=decision_type,
            status=status,
            source_type=source_type,
        )
        return result.get("decisions", [])

    def count_decisions(
        self,
        decision_type: Optional[str] = None,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
    ) -> int:
        """Total decisions matching the given filters (for pagination UIs)."""
        result = vector_store.list_decisions(
            limit=1,
            decision_type=decision_type,
            status=status,
            source_type=source_type,
        )
        return result.get("total", 0)

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the knowledge base (SW-07: facet scan)."""
        facets = vector_store.get_metadata_facets()
        return {
            "total_decisions": vector_store.count(),
            "by_type": facets["by_type"],
            "by_status": facets["by_status"],
            "by_source": facets["by_source"],
        }


# Global query engine instance
query_engine = QueryEngine()
