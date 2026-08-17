"""Token tracking and cost accounting for LLM calls.

Fixes AI-06: previously every LLM call (extraction, contradiction detection,
query synthesis) discarded its token usage, so there was no visibility into
operating cost. This module extracts usage from LangChain responses and
accumulates it in the durable state store.
"""

import logging
from typing import Any, Optional, Tuple

from storage.state_store import state_store

logger = logging.getLogger(__name__)


def extract_token_usage(response: Any) -> Tuple[int, int, int]:
    """Pull (prompt, completion, total) token counts from an LLM response.

    Works with LangChain ``AIMessage`` (``usage_metadata`` / ``llm_output``)
    and plain OpenAI-style ``ChatCompletion`` objects. Returns zeros when no
    usage data is available.
    """
    prompt = completion = total = 0

    # LangChain AIMessage.usage_metadata
    usage = getattr(response, "usage_metadata", None)
    if usage:
        prompt = int(usage.get("input_tokens", 0) or 0)
        completion = int(usage.get("output_tokens", 0) or 0)
        total = int(usage.get("total_tokens", prompt + completion) or 0)
        return prompt, completion, total

    # LangChain LLMResult.llm_output / response.response_metadata
    meta = getattr(response, "response_metadata", None) or {}
    token_usage = meta.get("token_usage") or meta.get("usage") or {}
    if token_usage:
        prompt = int(token_usage.get("prompt_tokens", 0) or 0)
        completion = int(token_usage.get("completion_tokens", 0) or 0)
        total = int(token_usage.get("total_tokens", prompt + completion) or 0)
        return prompt, completion, total

    # Raw OpenAI ChatCompletion
    usage = getattr(response, "usage", None)
    if usage is not None:
        prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion = int(getattr(usage, "completion_tokens", 0) or 0)
        total = int(getattr(usage, "total_tokens", prompt + completion) or 0)

    return prompt, completion, total


def record_usage(component: str, response: Any) -> Tuple[int, int, int]:
    """Extract usage from ``response`` and accumulate it under ``component``.

    Never raises — tracking failures must not break the calling pipeline.
    """
    try:
        prompt, completion, total = extract_token_usage(response)
        if total > 0:
            state_store.bump_tokens(component, prompt, completion, total)
            logger.debug(
                f"[tokens] {component}: +{total} "
                f"(prompt={prompt}, completion={completion})"
            )
        return prompt, completion, total
    except Exception as e:  # noqa: BLE001 - tracking must be best-effort
        logger.debug(f"Token tracking failed for {component}: {e}")
        return 0, 0, 0


def get_usage_summary() -> dict:
    """Return the accumulated token-usage summary."""
    return state_store.get_token_usage()
