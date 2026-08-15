"""FastAPI backend for Institutional Knowledge Agent."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import asyncio

from config import config
from models.decision import Decision, DecisionType, DecisionStatus, SourceType, Document, Contradiction
from storage.vector_store import vector_store
from api.query_engine import query_engine
from detector.contradiction_detector import detector
from ingestors.slack_ingestor import SlackIngester
from ingestors.docs_ingestor import GoogleDocsIngester
from ingestors.transcript_ingestor import MeetingTranscriptIngester
from processors.decision_extractor import DecisionExtractor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global state
ingestion_status = {
    "running": False,
    "last_run": None,
    "last_success": None,
    "items_processed": 0,
    "errors": []
}


class QueryRequest(BaseModel):
    """Request model for natural language queries."""
    question: str
    n_results: int = 10


class DecisionResponse(BaseModel):
    """Response model for decisions."""
    id: str
    title: str
    description: str
    rationale: str
    context: str
    decision_type: str
    status: str
    decision_makers: List[str]
    created_at: str
    tags: List[str]
    source_type: str
    confidence_score: float
    similarity: Optional[float] = None


class ContradictionResponse(BaseModel):
    """Response model for contradictions."""
    id: str
    decision_1_id: str
    decision_2_id: str
    conflict_description: str
    conflict_type: str
    severity: str
    confidence_score: float
    resolved: bool


class SourceStatus(BaseModel):
    """Status of a data source."""
    name: str
    connected: bool
    items_indexed: int
    last_sync: Optional[str]
    status: str
    errors: List[str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    logger.info("Starting Institutional Knowledge Agent API...")
    # Startup: Initialize components
    yield
    # Shutdown: Cleanup
    logger.info("Shutting down Institutional Knowledge Agent API...")


app = FastAPI(
    title="Institutional Knowledge Agent API",
    description="API for querying and managing institutional knowledge and decisions",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "decisions_count": vector_store.count()}


@app.get("/api/statistics")
async def get_statistics():
    """Get knowledge base statistics."""
    stats = query_engine.get_stats()
    return {
        "total_decisions": stats["total_decisions"],
        "by_type": stats["by_type"],
        "by_status": stats["by_status"],
        "by_source": stats["by_source"]
    }


@app.post("/api/query")
async def query_knowledge(request: QueryRequest):
    """Query the knowledge base with a natural language question."""
    try:
        result = await query_engine.query(request.question, request.n_results)
        return result
    except Exception as e:
        logger.error(f"Query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/decisions")
async def list_decisions(
    limit: int = 50,
    decision_type: Optional[str] = None,
    status: Optional[str] = None
):
    """List decisions with optional filters."""
    try:
        decisions = query_engine.list_decisions(
            limit=limit,
            decision_type=decision_type,
            status=status
        )
        
        # Format decisions for response
        formatted = []
        for dec in decisions:
            metadata = dec.get("metadata", {})
            formatted.append({
                "id": metadata.get("id"),
                "title": metadata.get("title"),
                "description": metadata.get("description"),
                "rationale": metadata.get("rationale"),
                "decision_type": metadata.get("decision_type"),
                "status": metadata.get("status"),
                "decision_makers": metadata.get("decision_makers", "").split(",") if metadata.get("decision_makers") else [],
                "created_at": metadata.get("created_at"),
                "tags": metadata.get("tags", "").split(",") if metadata.get("tags") else [],
                "source_type": metadata.get("source_type"),
                "confidence_score": float(metadata.get("confidence_score", 0.0))
            })
        
        return {"decisions": formatted, "total": len(formatted)}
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
        
        metadata = decision.get("metadata", {})
        return {
            "id": metadata.get("id"),
            "title": metadata.get("title"),
            "description": metadata.get("description"),
            "rationale": metadata.get("rationale"),
            "context": "",  # Not stored in metadata
            "decision_type": metadata.get("decision_type"),
            "status": metadata.get("status"),
            "decision_makers": metadata.get("decision_makers", "").split(",") if metadata.get("decision_makers") else [],
            "created_at": metadata.get("created_at"),
            "tags": metadata.get("tags", "").split(",") if metadata.get("tags") else [],
            "source_type": metadata.get("source_type"),
            "confidence_score": float(metadata.get("confidence_score", 0.0)),
            "document": decision.get("document", "")
        }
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
        
        # Reconstruct minimal decision for similarity search
        metadata = decision_data.get("metadata", {})
        
        # Search for similar decisions
        search_text = f"{metadata.get('title', '')} {metadata.get('description', '')} {metadata.get('rationale', '')}"
        results = vector_store.search_similar(search_text, n_results=limit + 1)
        
        # Filter out the original decision
        related = [r for r in results if r.get("id") != decision_id][:limit]
        
        return {"related": related, "total": len(related)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting related decisions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/decisions/{decision_id}/timeline")
async def get_decision_timeline(decision_id: str):
    """Get historical timeline of decisions related to a topic."""
    try:
        decision_data = vector_store.get_decision(decision_id)
        if not decision_data:
            raise HTTPException(status_code=404, detail="Decision not found")

        metadata = decision_data.get("metadata", {})
        
        # Get all decisions and filter by similar topics/tags
        all_decisions = vector_store.get_all_decisions(limit=1000)
        
        # Extract tags from the target decision
        target_tags = set(metadata.get("tags", "").split(",")) if metadata.get("tags") else set()
        target_type = metadata.get("decision_type", "")
        
        # Find decisions with overlapping tags or same type
        timeline_decisions = []
        for dec in all_decisions:
            dec_metadata = dec.get("metadata", {})
            dec_tags = set(dec_metadata.get("tags", "").split(",")) if dec_metadata.get("tags") else set()
            dec_type = dec_metadata.get("decision_type", "")
            
            # Include if tags overlap or same type
            if (target_tags & dec_tags) or (target_type == dec_type and target_type):
                timeline_decisions.append({
                    "id": dec_metadata.get("id"),
                    "title": dec_metadata.get("title"),
                    "created_at": dec_metadata.get("created_at"),
                    "status": dec_metadata.get("status"),
                    "type": dec_type,
                    "tags": dec_metadata.get("tags", ""),
                    "is_target": dec_metadata.get("id") == decision_id
                })
        
        # Sort by date
        timeline_decisions.sort(key=lambda x: x.get("created_at", ""))
        
        return {"timeline": timeline_decisions, "total": len(timeline_decisions)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting timeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# In-memory contradiction store (in production, persist to database)
contradiction_store: Dict[str, Contradiction] = {}


@app.get("/api/contradictions")
async def get_contradictions():
    """Get all detected contradictions."""
    contradictions_list = list(contradiction_store.values())
    
    return {
        "contradictions": [
            {
                "id": c.id,
                "decision_1_id": c.decision_1_id,
                "decision_2_id": c.decision_2_id,
                "conflict_description": c.conflict_description,
                "conflict_type": c.conflict_type,
                "severity": c.severity,
                "confidence_score": c.confidence_score,
                "resolved": c.resolved,
                "resolution_notes": c.resolution_notes,
                "detected_at": c.detected_at.isoformat()
            }
            for c in contradictions_list
        ],
        "total": len(contradictions_list)
    }


@app.post("/api/contradictions/check")
async def check_contradictions(background_tasks: BackgroundTasks):
    """Trigger contradiction detection across all decisions."""
    global ingestion_status
    
    if ingestion_status["running"]:
        return {"status": "already_running"}
    
    async def run_contradiction_check():
        ingestion_status["running"] = True
        ingestion_status["errors"] = []
        
        try:
            contradictions = await detector.run_periodic_check()
            ingestion_status["last_run"] = asyncio.get_event_loop().time()
            ingestion_status["last_success"] = asyncio.get_event_loop().time()
            ingestion_status["items_processed"] = len(contradictions)
            
            # Store contradictions in memory
            for c in contradictions:
                contradiction_store[c.id] = c
            
            logger.info(f"Contradiction check complete: {len(contradictions)} found")
            
        except Exception as e:
            logger.error(f"Contradiction check failed: {e}")
            ingestion_status["errors"].append(str(e))
        finally:
            ingestion_status["running"] = False
    
    background_tasks.add_task(run_contradiction_check)
    return {"status": "started"}


@app.post("/api/contradictions/{contradiction_id}/resolve")
async def resolve_contradiction(contradiction_id: str, action: dict):
    """Resolve or dismiss a contradiction."""
    if contradiction_id not in contradiction_store:
        raise HTTPException(status_code=404, detail="Contradiction not found")
    
    contradiction = contradiction_store[contradiction_id]
    action_type = action.get("action", "dismiss")
    notes = action.get("notes", "")
    
    if action_type == "resolve":
        contradiction.resolved = True
        contradiction.resolution_notes = f"Marked as resolved: {notes}"
        logger.info(f"Contradiction {contradiction_id} resolved: {notes}")
    elif action_type == "dismiss":
        contradiction.resolved = True
        contradiction.resolution_notes = f"Dismissed: {notes}"
        logger.info(f"Contradiction {contradiction_id} dismissed: {notes}")
    elif action_type == "mark_intentional":
        contradiction.resolved = True
        contradiction.resolution_notes = f"Marked as intentional change: {notes}"
        logger.info(f"Contradiction {contradiction_id} marked as intentional: {notes}")
    
    return {"status": "resolved", "id": contradiction_id}


@app.get("/api/sources")
async def get_sources():
    """Get status of all data sources."""
    sources = []
    
    # Slack status
    slack_configured = config.is_slack_enabled
    sources.append({
        "name": "Slack",
        "connected": slack_configured,
        "items_indexed": 0,  # Would need to track this
        "last_sync": None,
        "status": "configured" if slack_configured else "not_configured",
        "errors": []
    })
    
    # Google Docs status
    gdocs_configured = config.is_google_docs_enabled
    sources.append({
        "name": "Google Docs",
        "connected": gdocs_configured,
        "items_indexed": 0,
        "last_sync": None,
        "status": "configured" if gdocs_configured else "not_configured",
        "errors": []
    })
    
    # Meeting transcripts status
    sources.append({
        "name": "Meeting Transcripts",
        "connected": True,  # Always available
        "items_indexed": 0,
        "last_sync": None,
        "status": "ready",
        "errors": []
    })
    
    return {"sources": sources}


@app.post("/api/sources/{source_name}/sync")
async def sync_source(source_name: str, background_tasks: BackgroundTasks):
    """Trigger synchronization for a specific source."""
    global ingestion_status
    
    if ingestion_status["running"]:
        return {"status": "already_running"}
    
    async def run_sync():
        ingestion_status["running"] = True
        ingestion_status["errors"] = []
        
        try:
            extractor = DecisionExtractor()
            documents = []
            
            if source_name.lower() == "slack":
                if config.is_slack_enabled:
                    ingester = SlackIngester()
                    documents = await ingester.ingest_all_channels()
                else:
                    raise ValueError("Slack not configured")
                    
            elif source_name.lower() in ["google", "gdocs", "google_docs"]:
                if config.is_google_docs_enabled:
                    ingester = GoogleDocsIngester()
                    documents = await ingester.ingest_all_folders()
                else:
                    raise ValueError("Google Docs not configured")
                    
            elif source_name.lower() in ["transcripts", "meetings"]:
                ingester = MeetingTranscriptIngester()
                documents = await ingester.ingest_all_transcripts()
            
            # Process documents
            decisions_extracted = 0
            for doc in documents:
                decisions = await extractor.extract_decisions(doc)
                if decisions:
                    vector_store.add_decisions(decisions)
                    decisions_extracted += len(decisions)
            
            ingestion_status["last_run"] = asyncio.get_event_loop().time()
            ingestion_status["last_success"] = asyncio.get_event_loop().time()
            ingestion_status["items_processed"] = decisions_extracted
            
            logger.info(f"Sync complete: {len(documents)} documents, {decisions_extracted} decisions")
            
        except Exception as e:
            logger.error(f"Sync failed: {e}")
            ingestion_status["errors"].append(str(e))
        finally:
            ingestion_status["running"] = False
    
    background_tasks.add_task(run_sync)
    return {"status": "started"}


@app.get("/api/ingestion/status")
async def get_ingestion_status():
    """Get current ingestion status."""
    return ingestion_status


@app.get("/api/knowledge-gaps")
async def get_knowledge_gaps():
    """Identify potential knowledge gaps."""
    gaps = []
    
    decisions = vector_store.get_all_decisions(limit=1000)
    
    for dec in decisions:
        metadata = dec.get("metadata", {})
        
        # Check for missing rationale
        if not metadata.get("rationale") or metadata.get("rationale") == "N/A":
            gaps.append({
                "type": "missing_rationale",
                "decision_id": metadata.get("id"),
                "decision_title": metadata.get("title"),
                "severity": "high",
                "description": "Decision lacks documented rationale"
            })
        
        # Check for missing decision makers
        makers = metadata.get("decision_makers", "")
        if not makers or makers == "N/A":
            gaps.append({
                "type": "missing_decision_makers",
                "decision_id": metadata.get("id"),
                "decision_title": metadata.get("title"),
                "severity": "medium",
                "description": "No decision makers identified"
            })
        
        # Check for low confidence
        confidence = float(metadata.get("confidence_score", 1.0))
        if confidence < 0.7:
            gaps.append({
                "type": "low_confidence",
                "decision_id": metadata.get("id"),
                "decision_title": metadata.get("title"),
                "severity": "low",
                "description": f"Low confidence score: {confidence:.2f}"
            })
    
    return {"gaps": gaps, "total": len(gaps)}


@app.post("/api/decisions")
async def add_decision(decision: DecisionResponse):
    """Manually add a decision to the knowledge base."""
    try:
        from datetime import datetime
        
        decision_obj = Decision(
            id=decision.id,
            title=decision.title,
            description=decision.description,
            rationale=decision.rationale,
            context=getattr(decision, 'context', ''),
            decision_type=DecisionType(decision.decision_type),
            status=DecisionStatus(decision.status),
            decision_makers=decision.decision_makers,
            source_type=SourceType(decision.source_type),
            source_id=decision.id,
            source_text=decision.description,
            confidence_score=decision.confidence_score,
            tags=decision.tags
        )
        
        vector_store.add_decision(decision_obj)
        return {"status": "success", "id": decision.id}
    except Exception as e:
        logger.error(f"Error adding decision: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/decisions/{decision_id}")
async def delete_decision(decision_id: str):
    """Delete a decision from the knowledge base."""
    try:
        success = vector_store.delete_decision(decision_id)
        if success:
            return {"status": "deleted", "id": decision_id}
        else:
            raise HTTPException(status_code=404, detail="Decision not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting decision: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
