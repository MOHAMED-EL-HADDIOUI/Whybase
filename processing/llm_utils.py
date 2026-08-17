"""Shared LLM helpers: robust JSON parsing, retries, chunking, redaction.

Centralizes the fixes for AI-02 (brittle JSON parsing), AI-03 (no
chunking), AI-04 (no retry/timeout) and AI-14 (PII redaction) so all three
LLM components behave identically.
"""

import json
import logging
import re
from typing import Any, List, Optional, Tuple

from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import config
from tracking.token_tracker import record_usage

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- JSON ----

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?\d[\d\s().-]{8,}\d")


def strip_code_fences(text: str) -> str:
    """Remove markdown code fences (```json ... ```) around JSON output."""
    stripped = text.strip()
    fence = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)
    return fence.sub("", stripped).strip() if stripped.startswith("```") else stripped


def extract_json(text: str) -> Optional[Any]:
    """Robustly extract the first complete JSON object/array from LLM text.

    Fixes AI-02: the old ``find('{')/rfind('}')`` approach failed whenever
    the model wrapped output in code fences or trailing prose. This version
    tries direct parsing, then fence stripping, then a brace-balanced scan
    (string- and escape-aware).
    """
    if not text:
        return None

    candidates = [text.strip(), strip_code_fences(text)]
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    # Brace-balanced scan: track string state so braces inside quoted
    # values don't terminate the object early.
    for candidate in candidates:
        for opener, closer in (("{", "}"), ("[", "]")):
            start = candidate.find(opener)
            while start != -1:
                depth = 0
                in_string = False
                escaped = False
                for i in range(start, len(candidate)):
                    ch = candidate[i]
                    if in_string:
                        if escaped:
                            escaped = False
                        elif ch == "\\":
                            escaped = True
                        elif ch == '"':
                            in_string = False
                    else:
                        if ch == '"':
                            in_string = True
                        elif ch == opener:
                            depth += 1
                        elif ch == closer:
                            depth -= 1
                            if depth == 0:
                                try:
                                    return json.loads(candidate[start:i + 1])
                                except json.JSONDecodeError:
                                    break
                start = candidate.find(opener, start + 1)

    logger.warning("No parseable JSON found in LLM response")
    return None


# ------------------------------------------------------------- retries ----

# Exception types worth retrying: transient network/rate-limit/API errors.
try:
    import openai  # shipped with langchain-openai

    RETRYABLE_EXCEPTIONS: Tuple[type, ...] = (
        openai.APITimeoutError,
        openai.APIConnectionError,
        openai.RateLimitError,
        openai.InternalServerError,
    )
except ImportError:  # pragma: no cover - openai always present in practice
    RETRYABLE_EXCEPTIONS = (TimeoutError, ConnectionError)


async def invoke_with_retry(chain: Any, inputs: dict, component: str) -> Optional[Any]:
    """Invoke an LLM chain with exponential-backoff retries and token tracking.

    Fixes AI-04 (no retry/backoff/timeout) and AI-06 (usage tracking).
    Raises ``RetryError`` when all attempts fail — callers decide how to
    surface the failure instead of silently returning empty results (AI-05).
    """
    attempts = max(1, config.llm_max_retries)
    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(attempts),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        reraise=True,
    ):
        with attempt:
            response = await chain.ainvoke(inputs)
            record_usage(component, response)
            return response
    return None  # unreachable - AsyncRetrying raises on final failure


# ------------------------------------------------------------ chunking ----

def chunk_text(text: str, chunk_chars: Optional[int] = None, overlap: int = 200) -> List[str]:
    """Split text into overlapping chunks at paragraph boundaries (AI-03).

    Sentences/paragraphs are never cut mid-way, so decisions are not split
    across chunk boundaries without context.
    """
    chunk_chars = chunk_chars or config.extraction_chunk_chars
    if not text or len(text) <= chunk_chars:
        return [text] if text else []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: List[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current:
            chunks.append(current)
            # keep a small overlap for cross-boundary context
            current = current[-overlap:] if overlap else ""

    for para in paragraphs:
        # A single paragraph longer than the limit is hard-split on sentences
        if len(para) > chunk_chars:
            flush()
            sentence_buf = ""
            for sentence in re.split(r"(?<=[.!?])\s+", para):
                if sentence_buf and len(sentence_buf) + len(sentence) > chunk_chars:
                    chunks.append(sentence_buf.strip())
                    sentence_buf = sentence_buf[-overlap:] if overlap else ""
                sentence_buf += sentence + " "
            if sentence_buf.strip():
                chunks.append(sentence_buf.strip())
            current = ""
            continue

        if current and len(current) + len(para) + 2 > chunk_chars:
            flush()
        current = f"{current}\n\n{para}" if current else para

    flush()
    return [c for c in chunks if c.strip()]


# ----------------------------------------------------------- redaction ----

def redact_pii(text: str) -> str:
    """Mask emails and phone numbers in text stored in the knowledge base.

    Basic PII redaction (AI-14). Applied to the source excerpts persisted
    with each decision; the full unredacted text stays with the source.
    """
    if not text:
        return text
    text = _EMAIL_RE.sub("[email redacted]", text)
    text = _PHONE_RE.sub("[phone redacted]", text)
    return text
