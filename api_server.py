"""FastAPI backend for Whybase — the institutional knowledge agent.

Fixes applied here:
- SW-01: optional bearer-token auth (``config.api_key``), CORS origins from
  ``config.cors_origins`` (credentials disabled on the wildcard origin —
  browsers reject ``*`` + credentials anyway), and the server binds
  ``config.api_host``/``config.api_port`` (localhost by default) instead of
  0.0.0.0. Destructive routes (DELETE, sync, contradiction check) require
  auth whenever an API key is configured.
- SW-02: the contradiction store and ingestion status are persisted to the
  SQLite state store and reloaded on startup, so they survive restarts.
- SW-06/SW-08: all response formatters go through
  ``vector_store.hydrate_metadata`` — list fields (tags, decision_makers)
  are real lists and ``context`` is returned instead of a hardcoded "".
- SW-07: the decision timeline is built from a bounded semantic search plus
  one filtered query, not a 1000-document full fetch.
- SW-09: contradiction resolution takes a typed pydantic model, not a raw dict.
- SW-10: ``GET /api/decisions`` uses server-side filtering + pagination and
  returns the true match total.
- SW-15: simple in-memory rate limiting (N requests/window per client IP).
- AI-13: ``POST /api/feedback`` records answer-quality feedback.
- AI-14: per-source deletion endpoints (``vector_store.delete_by_source`` /
  ``delete_by_source_type``) and full-reindex support on source sync.
- AI-15: ``GET /api/system`` exposes degraded mode, embedding mode, prompt
  versions and token usage so the dashboard can surface them.
"""

import asyncio
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, List, Optional, Set

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from api.query_engine import query_engine
from config import config
from detector.contradiction_detector import detector
from ingestors.docs_ingestor import GoogleDocsIngester
from ingestors.slack_ingestor import SlackIngester
from ingestors.transcript_ingestor import MeetingTranscriptIngester
from models.decision import (
    Contradiction,
    ContradictionSeverity,
    Decision,
    DecisionStatus,
    DecisionType,
    Document,
    SourceType,
)
from processors.decision_extractor import DecisionExtractor
from storage.state_store import state_store
from storage.vector_store import vector_store
from tracking.token_tracker import get_usage_summary

# SW-13: console + rotating file logging (no unbounded log growth)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)
_file_handler = RotatingFileHandler(
    "api_server.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
)
_file_handler.setFormatter(
    logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
)
logging.getLogger().addHandler(_file_handler)


# ---------------------------------------------------------------- models ---

class QueryRequest(BaseModel):
    """Request model for natural language queries."""
    question: str
    n_results: int = Field(default=10, ge=1, le=50)


class DecisionCreate(BaseModel):
    """Request model for manually adding a decision (SW-09: typed)."""
    id: Optional[str] = None
    title: str
    description: str = ""
    rationale: str = ""
    context: str = ""
    decision_type: str = "other"
    status: str = "active"
    decision_makers: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    source_type: str = "document"
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)


class ContradictionResolveRequest(BaseModel):
    """Typed resolution action for a contradiction (SW-09)."""
    action: str = Field(
        ..., description="One of: resolve, dismiss, mark_intentional"
    )
    notes: str = ""


class FeedbackRequest(BaseModel):
    """Answer-quality feedback (AI-13)."""
    question: str = ""
    answer: str = ""
    rating: int = Field(..., ge=1, le=5)
    comment: str = ""


class SyncRequest(BaseModel):
    """Optional sync behavior (AI-14)."""
    full_reindex: bool = Field(
        default=False,
        description="Delete this source's existing decisions first, then re-ingest",
    )


# ------------------------------------------------------------- formatting --

def _format_decision(dec: Dict[str, Any], similarity: Optional[float] = None) -> Dict[str, Any]:
    """Format one vector-store record for the API (SW-06/SW-08).

    All metadata passes through ``hydrate_metadata`` so list fields arrive
    as real lists and numeric fields as numbers — no comma-splitting here.
    """
    metadata = vector_store.hydrate_metadata(dec.get("metadata", {}))
    payload: Dict[str, Any] = {
        "id": metadata.get("id"),
        "title": metadata.get("title", ""),
        "description": metadata.get("description", ""),
        "rationale": metadata.get("rationale", ""),
        "context": metadata.get("context", ""),  # SW-06: real field now
        "decision_type": metadata.get("decision_type", ""),
        "status": metadata.get("status", ""),
        "decision_makers": metadata.get("decision_makers", []),
        "stakeholders": metadata.get("stakeholders", []),
        "created_at": metadata.get("created_at", ""),
        "tags": metadata.get("tags", []),
        "source_type": metadata.get("source_type", ""),
        "source_id": metadata.get("source_id", ""),
        "confidence_score": metadata.get("confidence_score", 0.0),
    }
    if similarity is not None:
        payload["similarity"] = similarity
    return payload


def _format_contradiction(c: Contradiction) -> Dict[str, Any]:
    """Serialize a Contradiction for the API (severity as plain string)."""
    return {
        "id": c.id,
        "decision_1_id": c.decision_1_id,
        "decision_2_id": c.decision_2_id,
        "conflict_description": c.conflict_description,
        "conflict_type": c.conflict_type,
        "severity": c.severity.value if hasattr(c.severity, "value") else str(c.severity),
        "confidence_score": c.confidence_score,
        "resolved": c.resolved,
        "resolution_notes": c.resolution_notes,
        "detected_at": c.detected_at.isoformat(),
        "prompt_version": c.prompt_version,
    }


# ------------------------------------------- persisted runtime state (SW-02) --

# Source-name -> source_type values, for per-source deletion (AI-14).
_SOURCE_TYPES_BY_SOURCE: Dict[str, List[str]] = {
    "slack": [SourceType.SLACK.value],
    "google_docs": [SourceType.GOOGLE_DOCS.value],
    "transcripts": [SourceType.MEETING_TRANSCRIPT.value],
    "meetings": [SourceType.MEETING_TRANSCRIPT.value],
}


def _load_contradiction_store() -> Dict[str, Contradiction]:
    """Reload persisted contradictions (SW-02). Corrupt entries are skipped."""
    store: Dict[str, Contradiction] = {}
    for cid, raw in state_store.load_contradictions().items():
        try:
            data = dict(raw)
            data["severity"] = ContradictionSeverity.coerce(data.get("severity"))
            store[cid] = Contradiction(**data)
        except Exception as e:
            logger.warning(f"Skipping unpersistable contradiction {cid}: {e}")
    return store


def _persist_contradiction_store() -> None:
    state_store.save_contradictions(
        {cid: c.model_dump(mode="json") for cid, c in contradiction_store.items()}
    )


def _prune_contradictions_for_deleted(decision_ids: Set[str]) -> int:
    """Remove every contradiction whose either side was deleted.

    A contradiction is a relation between two decisions; once one of them is
    gone the record is orphaned — it cannot be acted on and the frontend
    would render dangling decision links. Callers pass the ids about to be
    deleted (single id, or the ids returned by the source/source-type
    helpers) and this runs the removal before persistence.
    """
    if not decision_ids:
        return 0
    orphaned = [
        cid
        for cid, c in contradiction_store.items()
        if c.decision_1_id in decision_ids or c.decision_2_id in decision_ids
    ]
    for cid in orphaned:
        del contradiction_store[cid]
    if orphaned:
        logger.info(
            f"Removed {len(orphaned)} orphaned contradictions after decision deletion"
        )
        _persist_contradiction_store()
    return len(orphaned)


def _default_ingestion_status() -> Dict[str, Any]:
    return {
        "running": False,
        "last_run": None,
        "last_success": None,
        "items_processed": 0,
        "errors": [],
    }


def _load_ingestion_status() -> Dict[str, Any]:
    """Reload persisted ingestion status; a crash leaves running=False."""
    status = _default_ingestion_status()
    status.update(state_store.load_ingestion_status() or {})
    status["running"] = False  # process restart implies nothing is running
    status["errors"] = list(status.get("errors") or [])[-10:]
    return status


def _persist_ingestion_status() -> None:
    state_store.save_ingestion_status(ingestion_status)


contradiction_store: Dict[str, Contradiction] = _load_contradiction_store()
ingestion_status: Dict[str, Any] = _load_ingestion_status()


# ------------------------------------------------------------------- app ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    logger.info(
        "Starting Whybase API "
        f"({vector_store.count()} decisions, "
        f"{len(contradiction_store)} contradictions restored, "
        f"LLM {'available' if query_engine.llm_available else 'degraded'})"
    )
    yield
    logger.info("Shutting down Whybase API...")
    try:
        state_store.close()
    except Exception:
        pass


app = FastAPI(
    title="Whybase API",
    description="API for querying and managing organizational decisions and knowledge",
    version="1.1.0",
    lifespan=lifespan,
)

# SW-01: CORS origins come from config. Credentials are only sent when the
# origin list is explicit — browsers reject Access-Control-Allow-Origin: *
# combined with credentials anyway.
_wildcard_cors = "*" in config.cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins,
    allow_credentials=not _wildcard_cors,
    allow_methods=["*"],
    allow_headers=["*", "Authorization"],
)

# ------------------------------------------------------ auth + rate limit --

# Routes that require an authenticated client when API_KEY is set (SW-01).
# Everything else stays readable for local dashboard development.
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_PUBLIC_PATHS = {"/health", "/openapi.json", "/docs", "/redoc"}


def _authenticated(request: Request) -> bool:
    if not config.api_key:
        return True
    auth = request.headers.get("Authorization", "")
    return auth == f"Bearer {config.api_key}"


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    """Bearer-token gate for mutating routes when API_KEY is configured."""
    path = request.url.path
    if (
        config.api_key
        and path not in _PUBLIC_PATHS
        and request.method in _WRITE_METHODS
        and not _authenticated(request)
    ):
        return JSONResponse(
            status_code=401,
            content={"detail": "Missing or invalid API key (Authorization: Bearer <API_KEY>)"},
        )
    return await call_next(request)


# In-memory sliding-window counters keyed by client IP (SW-15).
_rate_buckets: Dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Reject with 429 when a client exceeds rate_limit_requests/window."""
    now = time.monotonic()
    window = config.rate_limit_window_seconds
    bucket = _rate_buckets[request.client.host if request.client else "unknown"]
    while bucket and now - bucket[0] > window:
        bucket.popleft()
    if len(bucket) >= config.rate_limit_requests:
        return JSONResponse(
            status_code=429,
            content={"detail": f"Rate limit exceeded ({config.rate_limit_requests} requests per {window}s)"},
        )
    bucket.append(now)
    return await call_next(request)


# ------------------------------------------------------------ health/system --

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "decisions_count": vector_store.count()}


@app.get("/api/system")
async def get_system_status():
    """System status: degraded mode, embeddings, prompts, token usage (AI-15)."""
    return {
        "llm_available": query_engine.llm_available,
        "degraded_reason": query_engine.degraded_reason,
        "embeddings": "openai" if config.uses_openai_embeddings else "local",
        "prompt_versions": {
            "query_synthesis": query_engine.prompt_version,
            "contradiction_detection": detector.prompt_version,
        },
        "token_usage": get_usage_summary(),
        "thresholds": {
            "decision_confidence": config.decision_confidence_threshold,
            "contradiction_confidence": config.contradiction_confidence_threshold,
            "contradiction_similarity_prefilter": config.contradiction_similarity_prefilter,
        },
        "sources": {
            "slack": config.is_slack_enabled,
            "google_docs": config.is_google_docs_enabled,
            "transcript_directory": config.transcript_directory,
        },
    }


@app.get("/api/statistics")
async def get_statistics():
    """Get knowledge base statistics (SW-07: facet scan, no over-fetch)."""
    stats = query_engine.get_stats()
    return {
        "total_decisions": stats["total_decisions"],
        "by_type": stats["by_type"],
        "by_status": stats["by_status"],
        "by_source": stats["by_source"],
    }


@app.post("/api/query")
async def query_knowledge(request: QueryRequest):
    """Query the knowledge base with a natural language question."""
    try:
        result = await query_engine.query(request.question, request.n_results)
        # AI-15: make degraded mode visible to the client in every answer
        result.setdefault("llm_synthesized", False)
        if not query_engine.llm_available:
            result["degraded"] = True
            result["degraded_reason"] = query_engine.degraded_reason
        return result
    except Exception as e:
        logger.error(f"Query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --------------------------------------------------------------- decisions --

@app.get("/api/decisions")
async def list_decisions(
    limit: int = 50,
    offset: int = 0,
    decision_type: Optional[str] = None,
    status: Optional[str] = None,
    source_type: Optional[str] = None,
    search: Optional[str] = None,
    q: Optional[str] = None,
):
    """List decisions with server-side filters + pagination (SW-10).

    ``q`` is accepted as an alias for ``search`` (the frontend uses the
    former in some places).
    """
    search = search or q
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    try:
        if search:
            # Semantic search path: bounded, similarity-ordered
            results = vector_store.search_similar(search, n_results=limit)
            formatted = [
                _format_decision(r, similarity=r.get("similarity"))
                for r in results
            ]
            if decision_type:
                formatted = [d for d in formatted if d["decision_type"] == decision_type]
            if status:
                formatted = [d for d in formatted if d["status"] == status]
            return {"decisions": formatted, "total": len(formatted)}

        result = vector_store.list_decisions(
            limit=limit,
            offset=offset,
            decision_type=decision_type,
            status=status,
            source_type=source_type,
        )
        formatted = [_format_decision(dec) for dec in result.get("decisions", [])]
        return {
            "decisions": formatted,
            "total": result.get("total", len(formatted)),  # true match count
            "limit": limit,
            "offset": offset,
        }
    except Exception as e:
        logger.error(f"Error listing decisions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/decisions/{decision_id}")
async def get_decision(decision_id: str):
    """Get a specific decision by ID."""
    try:
        decision = vector_store.get_decision(decision_id)
        if not decision:
            raise HTTPException(status_code=404, detail="Decision not found")

        payload = _format_decision(decision)
        payload["document"] = decision.get("document", "")
        return payload
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting decision: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/decisions/{decision_id}/related")
async def get_related_decisions(decision_id: str, limit: int = 5):
    """Get decisions related to a specific decision."""
    try:
        decision_data = vector_store.get_decision(decision_id)
        if not decision_data:
            raise HTTPException(status_code=404, detail="Decision not found")

        metadata = vector_store.hydrate_metadata(decision_data.get("metadata", {}))
        search_text = (
            f"{metadata.get('title', '')} "
            f"{metadata.get('description', '')} "
            f"{metadata.get('rationale', '')}"
        )
        results = vector_store.search_similar(search_text, n_results=limit + 1)
        related = [
            _format_decision(r, similarity=r.get("similarity"))
            for r in results
            if r.get("id") != decision_id
        ][:limit]

        return {"related": related, "total": len(related)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting related decisions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/decisions/{decision_id}/timeline")
async def get_decision_timeline(decision_id: str, limit: int = 50):
    """Topic timeline around one decision (SW-07: bounded search, no 1000-fetch)."""
    try:
        decision_data = vector_store.get_decision(decision_id)
        if not decision_data:
            raise HTTPException(status_code=404, detail="Decision not found")

        metadata = vector_store.hydrate_metadata(decision_data.get("metadata", {}))
        target_tags = set(metadata.get("tags", []))
        target_type = metadata.get("decision_type", "")
        limit = max(1, min(limit, 200))

        # Seed with semantically close decisions plus same-type decisions
        search_text = (
            f"{metadata.get('title', '')} "
            f"{metadata.get('description', '')} "
            f"{metadata.get('rationale', '')}"
        )
        candidates = vector_store.search_similar(search_text, n_results=limit)
        if target_type:
            same_type = vector_store.list_decisions(
                limit=limit, decision_type=target_type
            ).get("decisions", [])
            seen = {c.get("id") for c in candidates}
            candidates.extend(d for d in same_type if d.get("id") not in seen)

        timeline_decisions = []
        for dec in candidates:
            dec_metadata = vector_store.hydrate_metadata(dec.get("metadata", {}))
            dec_tags = set(dec_metadata.get("tags", []))
            dec_type = dec_metadata.get("decision_type", "")
            related = bool(
                (target_tags & dec_tags)
                or (target_type and dec_type == target_type)
                or dec.get("id") == decision_id
                or (dec.get("similarity") or 0) > 0.4
            )
            if not related:
                continue
            timeline_decisions.append({
                "id": dec_metadata.get("id"),
                "title": dec_metadata.get("title"),
                "created_at": dec_metadata.get("created_at", ""),
                "status": dec_metadata.get("status", ""),
                "type": dec_type,
                "tags": sorted(dec_tags),
                "is_target": dec_metadata.get("id") == decision_id,
            })

        timeline_decisions.sort(key=lambda x: x.get("created_at", "") or "")
        timeline_decisions = timeline_decisions[:limit]
        return {"timeline": timeline_decisions, "total": len(timeline_decisions)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting timeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/decisions")
async def add_decision(payload: DecisionCreate):
    """Manually add a decision to the knowledge base (SW-09: typed model)."""
    try:
        decision_id = payload.id or f"manual_{int(time.time() * 1000)}"
        try:
            decision_type = DecisionType(payload.decision_type)
        except ValueError:
            decision_type = DecisionType.OTHER
        try:
            status = DecisionStatus(payload.status)
        except ValueError:
            status = DecisionStatus.ACTIVE
        try:
            source_type = SourceType(payload.source_type)
        except ValueError:
            source_type = SourceType.DOCUMENT

        decision_obj = Decision(
            id=decision_id,
            title=payload.title,
            description=payload.description,
            rationale=payload.rationale,
            context=payload.context,
            decision_type=decision_type,
            status=status,
            decision_makers=payload.decision_makers,
            source_type=source_type,
            source_id=decision_id,
            source_text=payload.description,
            confidence_score=payload.confidence_score,
            tags=payload.tags,
            prompt_version="manual",
        )

        vector_store.add_decision(decision_obj)
        return {"status": "success", "id": decision_id}
    except Exception as e:
        logger.error(f"Error adding decision: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/decisions/{decision_id}")
async def delete_decision(decision_id: str):
    """Delete a decision from the knowledge base (auth-gated, SW-01)."""
    try:
        # Chroma's delete() is a silent no-op for unknown ids, so verify
        # existence first to return a truthful 404.
        if vector_store.get_decision(decision_id) is None:
            raise HTTPException(status_code=404, detail="Decision not found")
        vector_store.delete_decision(decision_id)
        pruned = _prune_contradictions_for_deleted({decision_id})
        return {"status": "deleted", "id": decision_id, "contradictions_pruned": pruned}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting decision: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/decisions/source-type/{source_type}")
async def delete_decisions_by_source_type(source_type: str):
    """Delete every decision from one source type (AI-14: right to erasure)."""
    try:
        source_type_enum = SourceType(source_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown source_type '{source_type}'",
        )
    ids = set(vector_store.get_ids_by_source_type(source_type_enum.value))
    deleted = vector_store.delete_by_source_type(source_type_enum.value)
    pruned = _prune_contradictions_for_deleted(ids)
    logger.info(f"Deleted {deleted} decisions for source_type={source_type}")
    return {
        "status": "deleted",
        "source_type": source_type,
        "deleted": deleted,
        "contradictions_pruned": pruned,
    }


@app.delete("/api/decisions/source/{source_id}")
async def delete_decisions_by_source(source_id: str):
    """Delete every decision extracted from one source document (AI-14)."""
    ids = set(vector_store.get_ids_by_source(source_id))
    deleted = vector_store.delete_by_source(source_id)
    if deleted == 0:
        raise HTTPException(status_code=404, detail="No decisions found for this source")
    pruned = _prune_contradictions_for_deleted(ids)
    logger.info(f"Deleted {deleted} decisions for source_id={source_id}")
    return {
        "status": "deleted",
        "source_id": source_id,
        "deleted": deleted,
        "contradictions_pruned": pruned,
    }


# ---------------------------------------------------------- contradictions --

@app.get("/api/contradictions")
async def get_contradictions(resolved: Optional[bool] = None):
    """Get detected contradictions (persisted across restarts — SW-02).

    No param means "open contradictions only" — that is what the dashboard
    count and the Contradictions page's open tab both rely on. Pass
    ``resolved=true`` for the resolved tab.
    """
    target = resolved if resolved is not None else False
    contradictions_list = [
        c for c in contradiction_store.values() if c.resolved == target
    ]
    return {
        "contradictions": [_format_contradiction(c) for c in contradictions_list],
        "total": len(contradictions_list),
    }


@app.get("/api/contradictions/{contradiction_id}")
async def get_contradiction(contradiction_id: str):
    """Get one contradiction with its two decisions inlined."""
    contradiction = contradiction_store.get(contradiction_id)
    if not contradiction:
        raise HTTPException(status_code=404, detail="Contradiction not found")
    payload = _format_contradiction(contradiction)
    payload["decision_1"] = None
    payload["decision_2"] = None
    d1 = vector_store.get_decision(contradiction.decision_1_id)
    d2 = vector_store.get_decision(contradiction.decision_2_id)
    if d1:
        payload["decision_1"] = _format_decision(d1)
    if d2:
        payload["decision_2"] = _format_decision(d2)
    return payload


@app.post("/api/contradictions/check")
async def check_contradictions(background_tasks: BackgroundTasks):
    """Trigger contradiction detection across all decisions."""
    if ingestion_status["running"]:
        return {"status": "already_running"}

    async def run_contradiction_check():
        ingestion_status["running"] = True
        ingestion_status["errors"] = []
        _persist_ingestion_status()

        try:
            contradictions = await detector.run_periodic_check()
            now = datetime.now(timezone.utc).isoformat()
            ingestion_status["last_run"] = now
            ingestion_status["last_success"] = now
            ingestion_status["items_processed"] = len(contradictions)

            # Persist every verdict (SW-02): new findings merge into the store
            for c in contradictions:
                contradiction_store[c.id] = c
            _persist_contradiction_store()

            logger.info(f"Contradiction check complete: {len(contradictions)} found")
        except Exception as e:
            logger.error(f"Contradiction check failed: {e}")
            ingestion_status["errors"] = (ingestion_status["errors"] + [str(e)])[-10:]
            ingestion_status["last_run"] = datetime.now(timezone.utc).isoformat()
        finally:
            ingestion_status["running"] = False
            _persist_ingestion_status()

    background_tasks.add_task(run_contradiction_check)
    return {"status": "started"}


@app.post("/api/contradictions/{contradiction_id}/resolve")
async def resolve_contradiction(
    contradiction_id: str, request: ContradictionResolveRequest
):
    """Resolve or dismiss a contradiction (SW-09: typed request, persisted)."""
    contradiction = contradiction_store.get(contradiction_id)
    if not contradiction:
        raise HTTPException(status_code=404, detail="Contradiction not found")

    action_type = request.action
    notes = request.notes
    if action_type not in {"resolve", "dismiss", "mark_intentional"}:
        raise HTTPException(
            status_code=422,
            detail="action must be one of: resolve, dismiss, mark_intentional",
        )

    if action_type == "resolve":
        contradiction.resolved = True
        contradiction.resolution_notes = f"Marked as resolved: {notes}"
    elif action_type == "dismiss":
        contradiction.resolved = True
        contradiction.resolution_notes = f"Dismissed: {notes}"
    else:  # mark_intentional
        contradiction.resolved = True
        contradiction.resolution_notes = f"Marked as intentional change: {notes}"
    logger.info(f"Contradiction {contradiction_id} {action_type}: {notes}")

    _persist_contradiction_store()
    return {"status": "resolved", "id": contradiction_id, "action": action_type}


# ------------------------------------------------------------------ feedback --

@app.post("/api/feedback")
async def submit_feedback(feedback: FeedbackRequest):
    """Record answer-quality feedback (AI-13: closes the quality loop)."""
    record = feedback.model_dump()
    record["created_at"] = datetime.now(timezone.utc).isoformat()
    state_store.record_feedback(record)
    logger.info(f"Feedback recorded: rating={feedback.rating}")
    return {"status": "recorded", "rating": feedback.rating}


@app.get("/api/feedback")
async def get_feedback(limit: int = 200):
    """List recent feedback records, newest first."""
    records = state_store.list_feedback(limit=max(1, min(limit, 1000)))
    return {"feedback": records, "total": len(records)}


# ----------------------------------------------------------------- sources --

def _source_items_indexed(source_types: List[str]) -> int:
    """Count decisions indexed for the given source types."""
    total = 0
    for st in source_types:
        try:
            total += vector_store.list_decisions(limit=1, source_type=st).get("total", 0)
        except Exception:
            continue
    return total


@app.get("/api/sources")
async def get_sources():
    """Status of all data sources, with real indexed counts (SW-02/07)."""
    sources = []

    slack_configured = config.is_slack_enabled
    sources.append({
        "name": "Slack",
        "connected": slack_configured,
        "items_indexed": _source_items_indexed([SourceType.SLACK.value]),
        "last_sync": state_store.get_kv("last_sync", "slack"),
        "status": "configured" if slack_configured else "not_configured",
        "errors": [],
    })

    gdocs_configured = config.is_google_docs_enabled
    sources.append({
        "name": "Google Docs",
        "connected": gdocs_configured,
        "items_indexed": _source_items_indexed([SourceType.GOOGLE_DOCS.value]),
        "last_sync": state_store.get_kv("last_sync", "google_docs"),
        "status": "configured" if gdocs_configured else "not_configured",
        "errors": [],
    })

    sources.append({
        "name": "Meeting Transcripts",
        "connected": True,  # local directory, always available
        "items_indexed": _source_items_indexed([SourceType.MEETING_TRANSCRIPT.value]),
        "last_sync": state_store.get_kv("last_sync", "transcripts"),
        "status": "ready",
        "errors": [],
    })

    return {"sources": sources}


@app.post("/api/sources/{source_name}/sync")
async def sync_source(
    source_name: str,
    background_tasks: BackgroundTasks,
    request: Optional[SyncRequest] = None,
):
    """Trigger synchronization for a specific source."""
    if ingestion_status["running"]:
        return {"status": "already_running"}

    opts = request or SyncRequest()
    canonical = {
        "slack": "slack",
        "google": "google_docs",
        "gdocs": "google_docs",
        "google_docs": "google_docs",
        "transcripts": "transcripts",
        "meetings": "transcripts",
    }.get(source_name.lower())
    if not canonical:
        raise HTTPException(status_code=404, detail=f"Unknown source: {source_name}")

    async def run_sync():
        ingestion_status["running"] = True
        ingestion_status["errors"] = []
        _persist_ingestion_status()

        try:
            extractor = DecisionExtractor()
            documents: List[Document] = []

            if canonical == "slack":
                if config.is_slack_enabled:
                    ingester = SlackIngester()
                    documents = await ingester.ingest_all_channels()
                else:
                    raise ValueError("Slack not configured")
            elif canonical == "google_docs":
                if config.is_google_docs_enabled:
                    ingester = GoogleDocsIngester()
                    documents = await ingester.ingest_all_folders()
                else:
                    raise ValueError("Google Docs not configured")
            else:  # transcripts
                ingester = MeetingTranscriptIngester()
                documents = await ingester.ingest_all_transcripts()

            # AI-14: full reindex wipes this source's decisions first so
            # removed source documents don't linger in the knowledge base.
            if opts.full_reindex:
                removed = 0
                orphan_ids: Set[str] = set()
                for st in _SOURCE_TYPES_BY_SOURCE.get(canonical, []):
                    orphan_ids.update(vector_store.get_ids_by_source_type(st))
                    removed += vector_store.delete_by_source_type(st)
                _prune_contradictions_for_deleted(orphan_ids)
                logger.info(
                    f"Full reindex for {canonical}: removed {removed} existing decisions"
                )

            decisions_extracted = 0
            for doc in documents:
                decisions = await extractor.extract_decisions(doc)
                if decisions:
                    vector_store.add_decisions(decisions)
                    decisions_extracted += len(decisions)

            now = datetime.now(timezone.utc).isoformat()
            ingestion_status["last_run"] = now
            ingestion_status["last_success"] = now
            ingestion_status["items_processed"] = decisions_extracted
            state_store.set_kv("last_sync", canonical, now)

            logger.info(
                f"Sync complete ({canonical}): {len(documents)} documents, "
                f"{decisions_extracted} decisions"
            )
        except Exception as e:
            logger.error(f"Sync failed ({canonical}): {e}")
            ingestion_status["errors"] = (ingestion_status["errors"] + [str(e)])[-10:]
            ingestion_status["last_run"] = datetime.now(timezone.utc).isoformat()
        finally:
            ingestion_status["running"] = False
            _persist_ingestion_status()

    background_tasks.add_task(run_sync)
    return {"status": "started", "source": canonical, "full_reindex": opts.full_reindex}


@app.get("/api/ingestion/status")
async def get_ingestion_status():
    """Get current ingestion status (persisted across restarts — SW-02)."""
    return ingestion_status


@app.get("/api/knowledge-gaps")
async def get_knowledge_gaps(limit: int = 1000):
    """Identify potential knowledge gaps (paginated scan, hydrated metadata)."""
    gaps = []
    page_size = 200
    offset = 0
    scanned = 0
    max_scan = max(1, min(limit, 5000))

    while scanned < max_scan:
        result = vector_store.list_decisions(
            limit=page_size, offset=offset
        )
        decisions = result.get("decisions", [])
        if not decisions:
            break
        scanned += len(decisions)
        offset += len(decisions)

        for dec in decisions:
            metadata = vector_store.hydrate_metadata(dec.get("metadata", {}))

            if not metadata.get("rationale") or metadata.get("rationale") == "N/A":
                gaps.append({
                    "type": "missing_rationale",
                    "decision_id": metadata.get("id"),
                    "decision_title": metadata.get("title"),
                    "severity": "high",
                    "description": "Decision lacks documented rationale",
                })

            if not metadata.get("decision_makers"):
                gaps.append({
                    "type": "missing_decision_makers",
                    "decision_id": metadata.get("id"),
                    "decision_title": metadata.get("title"),
                    "severity": "medium",
                    "description": "No decision makers identified",
                })

            confidence = float(metadata.get("confidence_score", 1.0) or 0.0)
            if confidence < config.decision_confidence_threshold:
                gaps.append({
                    "type": "low_confidence",
                    "decision_id": metadata.get("id"),
                    "decision_title": metadata.get("title"),
                    "severity": "low",
                    "description": f"Low confidence score: {confidence:.2f}",
                })

    return {"gaps": gaps, "total": len(gaps), "decisions_scanned": scanned}


# ---------------------------------------------------- static dashboard ---
# Serve the built React dashboard when present (the Docker image copies the
# Vite build output to ./static). Registered last so it never shadows /api/*,
# /health, or the docs routes; unknown paths fall back to index.html for
# client-side routing (UX-06 404 handling lives in the SPA).
from pathlib import Path
_static_dir = Path(__file__).parent / "static"
if _static_dir.is_dir():
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    _assets_dir = _static_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        candidate = _static_dir / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_static_dir / "index.html")


if __name__ == "__main__":
    import uvicorn

    # SW-01: bind comes from config (localhost by default; set API_HOST to
    # expose externally — ideally behind a proxy with TLS when using API_KEY).
    if not config.api_key and config.api_host not in ("127.0.0.1", "localhost"):
        logger.warning(
            "API_KEY is not set but API_HOST is network-facing "
            f"({config.api_host}). All write routes are unprotected."
        )
    uvicorn.run(app, host=config.api_host, port=config.api_port)
