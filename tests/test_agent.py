"""Test suite for Whybase — the institutional knowledge agent."""

import pytest
import asyncio
from datetime import datetime

from models.decision import Decision, DecisionType, DecisionStatus, SourceType, Contradiction
from config import config


class TestDecisionModel:
    """Tests for the Decision model."""
    
    def test_create_decision(self):
        """Test creating a basic decision."""
        decision = Decision(
            id="test_001",
            title="Test Decision",
            description="A test decision",
            rationale="Because testing is important",
            context="Unit testing scenario",
            decision_type=DecisionType.TECHNICAL,
            status=DecisionStatus.ACTIVE,
            decision_makers=["Tester"],
            source_type=SourceType.SLACK,
            source_id="test_source",
            source_text="We decided to test this",
            confidence_score=0.95,
            tags=["testing", "unit-tests"]
        )
        
        assert decision.id == "test_001"
        assert decision.title == "Test Decision"
        assert decision.decision_type == DecisionType.TECHNICAL
        assert decision.status == DecisionStatus.ACTIVE
        assert len(decision.tags) == 2
    
    def test_decision_defaults(self):
        """Test default values in Decision model."""
        decision = Decision(
            id="test_002",
            title="Simple Decision",
            description="No optional fields",
            rationale="Just because",
            context="Context here",
            source_type=SourceType.DOCUMENT,
            source_id="doc_123",
            source_text="Text",
            confidence_score=0.8
        )
        
        assert decision.decision_type == DecisionType.OTHER
        assert decision.status == DecisionStatus.ACTIVE
        assert decision.decision_makers == []
        assert decision.tags == []
        assert decision.related_decision_ids == []
    
    def test_decision_serialization(self):
        """Test serializing and deserializing a decision."""
        original = Decision(
            id="test_003",
            title="Serialization Test",
            description="Testing JSON serialization",
            rationale="To ensure data persistence",
            context="Database storage scenario",
            decision_type=DecisionType.BUSINESS,
            status=DecisionStatus.PROPOSED,
            decision_makers=["Alice", "Bob"],
            source_type=SourceType.GOOGLE_DOCS,
            source_id="gdoc_abc",
            source_text="Let's serialize this",
            confidence_score=0.88,
            tags=["serialization", "json"]
        )
        
        # Serialize
        json_data = original.model_dump()
        
        # Deserialize
        restored = Decision(**json_data)
        
        assert restored.id == original.id
        assert restored.title == original.title
        assert restored.decision_type == original.decision_type
        assert restored.decision_makers == original.decision_makers


class TestContradictionModel:
    """Tests for the Contradiction model."""
    
    def test_create_contradiction(self):
        """Test creating a contradiction."""
        contradiction = Contradiction(
            id="cont_001",
            decision_1_id="dec_001",
            decision_2_id="dec_002",
            conflict_description="These decisions contradict each other",
            conflict_type="direct_contradiction",
            severity="high",
            confidence_score=0.85
        )
        
        assert contradiction.decision_1_id == "dec_001"
        assert contradiction.decision_2_id == "dec_002"
        assert contradiction.severity == "high"
        assert contradiction.confidence_score == 0.85
        assert contradiction.resolved is False
    
    def test_contradiction_defaults(self):
        """Test default values in Contradiction model."""
        contradiction = Contradiction(
            id="cont_002",
            decision_1_id="dec_003",
            decision_2_id="dec_004",
            conflict_description="Minor conflict",
            conflict_type="partial_overlap",
            confidence_score=0.6
        )
        
        assert contradiction.severity == "medium"
        assert contradiction.resolved is False
        assert contradiction.resolution_notes is None


class TestConfig:
    """Tests for configuration."""
    
    def test_config_loads(self):
        """Test that config loads without errors."""
        assert config is not None
        assert hasattr(config, 'openai_model')
        assert hasattr(config, 'chroma_collection_name')
    
    def test_config_properties(self):
        """Test config property methods."""
        # These should not raise errors even if tokens are not set
        _ = config.is_slack_enabled
        _ = config.is_google_docs_enabled

    def test_placeholder_key_means_llm_unavailable(self):
        """The .env.example placeholder must behave exactly like no key."""
        from config import Config

        c = Config(openai_api_key="your_openai_api_key_here")
        assert c.llm_available is False
        assert "api_key" not in c.llm_client_config

    def test_missing_key_means_llm_unavailable(self):
        from config import Config

        c = Config(openai_api_key="")
        assert c.llm_available is False
        assert "api_key" not in c.llm_client_config

    def test_real_key_is_passed_through(self):
        from config import Config

        c = Config(openai_api_key="sk-test-key")
        assert c.llm_available is True
        assert c.llm_client_config["api_key"] == "sk-test-key"

    def test_llm_components_construct_without_key(self):
        """No-key degradation: the LLM singletons must not crash at
        construction when only a placeholder key is configured (they
        leave the chain unset and fail at call time instead)."""
        from detector.contradiction_detector import ContradictionDetector
        from processors.decision_extractor import DecisionExtractor

        # conftest scrubs OPENAI_API_KEY to the placeholder, so these
        # constructors run in degraded mode under the test suite.
        assert config.llm_available is False

        extractor = DecisionExtractor()
        assert extractor.llm_available is False
        assert extractor.chain is None
        assert extractor.repair_chain is None

        detector = ContradictionDetector()
        assert detector.llm_available is False
        assert detector.chain is None


@pytest.mark.asyncio
class TestVectorStore:
    """Tests for vector store operations."""
    
    async def test_add_and_search_decision(self):
        """Test adding a decision and searching for it."""
        from storage.vector_store import vector_store
        
        # Create test decision
        decision = Decision(
            id="test_vec_001",
            title="Vector Store Test",
            description="Testing vector store functionality",
            rationale="To verify search works",
            context="Integration testing",
            decision_type=DecisionType.TECHNICAL,
            source_type=SourceType.DOCUMENT,
            source_id="test_doc",
            source_text="Vector store test text",
            confidence_score=0.9
        )
        
        # Add to store
        result = vector_store.add_decision(decision)
        assert result is True
        
        # Search for it
        results = vector_store.search_similar("vector store test", n_results=5)
        assert len(results) > 0
        
        # Verify the decision is in results
        ids = [r.get("id") for r in results]
        assert "test_vec_001" in ids
        
        # Clean up
        vector_store.delete_decision("test_vec_001")
    
    async def test_batch_add_decisions(self):
        """Test adding multiple decisions at once."""
        from storage.vector_store import vector_store
        
        decisions = [
            Decision(
                id=f"test_batch_{i}",
                title=f"Batch Test {i}",
                description=f"Testing batch operation {i}",
                rationale="Batch testing",
                context="Unit tests",
                decision_type=DecisionType.TECHNICAL,
                source_type=SourceType.DOCUMENT,
                source_id=f"test_doc_{i}",
                source_text=f"Batch test {i}",
                confidence_score=0.9
            )
            for i in range(3)
        ]
        
        count = vector_store.add_decisions(decisions)
        assert count == 3
        
        # Clean up
        for dec in decisions:
            vector_store.delete_decision(dec.id)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
