"""Data models for decisions extracted from conversations and documents."""

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
from enum import Enum


def _utcnow() -> datetime:
    """Timezone-aware UTC now (datetime.utcnow is deprecated — SW-13)."""
    return datetime.now(timezone.utc)


class DecisionType(str, Enum):
    """Types of decisions that can be made."""
    TECHNICAL = "technical"
    PRODUCT = "product"
    BUSINESS = "business"
    PROCESS = "process"
    HIRING = "hiring"
    STRATEGIC = "strategic"
    OTHER = "other"


class DecisionStatus(str, Enum):
    """Status of a decision."""
    PROPOSED = "proposed"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    REVERSED = "reversed"


class SourceType(str, Enum):
    """Source type where the decision was found."""
    SLACK = "slack"
    GOOGLE_DOCS = "google_docs"
    MEETING_TRANSCRIPT = "meeting_transcript"
    EMAIL = "email"
    DOCUMENT = "document"


class Decision(BaseModel):
    """Represents a decision extracted from conversations or documents."""
    
    id: str = Field(..., description="Unique identifier for the decision")
    title: str = Field(..., description="Short title summarizing the decision")
    description: str = Field(..., description="Detailed description of what was decided")
    rationale: str = Field(..., description="Why this decision was made")
    context: str = Field(..., description="Background context leading to the decision")
    
    # Classification
    decision_type: DecisionType = Field(default=DecisionType.OTHER)
    status: DecisionStatus = Field(default=DecisionStatus.ACTIVE)
    
    # People involved
    decision_makers: List[str] = Field(default_factory=list, description="People who made the decision")
    stakeholders: List[str] = Field(default_factory=list, description="People affected by the decision")
    
    # Timing
    created_at: datetime = Field(default_factory=_utcnow)
    decision_date: Optional[datetime] = Field(None, description="When the decision was made")
    
    # Source information
    source_type: SourceType
    source_id: str = Field(..., description="ID of the source document/message")
    source_url: Optional[str] = Field(None, description="URL to the original source")
    source_text: str = Field(..., description="Original text from which decision was extracted")
    
    # Confidence and metadata
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence in extraction accuracy")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    
    # Relationships
    related_decision_ids: List[str] = Field(default_factory=list, description="IDs of related decisions")
    supersedes: Optional[str] = Field(None, description="ID of decision this one replaces")

    # Provenance (AI-10): which prompt template version produced this decision
    prompt_version: Optional[str] = Field(None, description="Prompt template version used for extraction")

    # Embedding for semantic search
    embedding: Optional[List[float]] = Field(None, description="Vector embedding for semantic search")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "dec_001",
                "title": "Migrate to AWS from GCP",
                "description": "Decision to migrate all infrastructure from Google Cloud Platform to Amazon Web Services",
                "rationale": "AWS offers better pricing for our workload, more mature services in our region, and better integration with our existing tools",
                "context": "After 6 months of evaluation and POC testing, the infrastructure team recommended migration",
                "decision_type": "technical",
                "status": "active",
                "decision_makers": ["Alice Chen", "Bob Smith"],
                "source_type": "slack",
                "source_id": "C12345-1699900000",
                "confidence_score": 0.95,
                "tags": ["infrastructure", "cloud", "migration"]
            }
        }


class ContradictionSeverity(str, Enum):
    """Severity of a detected contradiction (AI-12: typed, not free-form)."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @classmethod
    def coerce(cls, value: object) -> "ContradictionSeverity":
        """Parse an LLM-supplied severity string, defaulting to MEDIUM."""
        try:
            return cls(str(value).strip().lower())
        except (ValueError, AttributeError):
            return cls.MEDIUM


class Contradiction(BaseModel):
    """Represents a contradiction between two decisions."""

    id: str = Field(..., description="Unique identifier for the contradiction")
    decision_1_id: str = Field(..., description="ID of the first decision")
    decision_2_id: str = Field(..., description="ID of the second decision")

    # Description of the conflict
    conflict_description: str = Field(..., description="Description of how these decisions conflict")
    conflict_type: str = Field(..., description="Type of conflict (e.g., 'direct_contradiction', 'partial_overlap')")

    # Severity (AI-12: typed enum with coercion for LLM output)
    severity: ContradictionSeverity = Field(default=ContradictionSeverity.MEDIUM)

    # Detection metadata
    detected_at: datetime = Field(default_factory=_utcnow)
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence in contradiction detection")

    # Resolution
    resolved: bool = Field(default=False)
    resolution_notes: Optional[str] = Field(None, description="Notes on how the contradiction was resolved")

    # Provenance (AI-10)
    prompt_version: Optional[str] = Field(None, description="Prompt template version used for detection")


class Document(BaseModel):
    """Represents a document or message that may contain decisions."""
    
    id: str = Field(..., description="Unique identifier for the document")
    content: str = Field(..., description="Full text content of the document")
    source_type: SourceType
    metadata: dict = Field(default_factory=dict, description="Additional metadata about the document")
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    
    # Processing status
    processed: bool = Field(default=False)
    decisions_extracted: List[str] = Field(default_factory=list, description="IDs of decisions extracted from this document")
