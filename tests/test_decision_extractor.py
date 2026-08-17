"""Tests for processors/decision_extractor.py — pure helpers, no LLM calls."""

import pytest

from config import config
from models.decision import DecisionStatus, DecisionType, Document, SourceType
from processors.decision_extractor import extractor


@pytest.fixture(autouse=True)
def _standard_threshold(monkeypatch):
    """Pin the confidence threshold so tests are .env-independent."""
    monkeypatch.setattr(config, "decision_confidence_threshold", 0.7)


def _document(**overrides) -> Document:
    defaults = dict(
        id="doc_test",
        content="Some content",
        source_type=SourceType.SLACK,
        metadata={},
    )
    defaults.update(overrides)
    return Document(**defaults)


class TestGenerateDecisionId:
    def test_deterministic(self):
        assert extractor._generate_decision_id("s1", "t") == \
            extractor._generate_decision_id("s1", "t")

    def test_format(self):
        decision_id = extractor._generate_decision_id("s1", "title")
        assert decision_id.startswith("dec_")
        assert len(decision_id) == len("dec_") + 12

    def test_differs_by_source_and_title(self):
        base = extractor._generate_decision_id("s1", "t")
        assert base != extractor._generate_decision_id("s2", "t")
        assert base != extractor._generate_decision_id("s1", "u")


class TestParseResponseText:
    def test_valid_parser_json(self):
        text = '{"decisions": [{"title": "A", "confidence_score": 0.9}]}'
        parsed = extractor._parse_response_text(text)
        assert parsed == [{"title": "A", "confidence_score": 0.9}]

    def test_fenced_json_with_decisions_key(self):
        text = '```json\n{"decisions": [{"title": "B"}]}\n```'
        assert extractor._parse_response_text(text) == [{"title": "B"}]

    def test_bare_list(self):
        assert extractor._parse_response_text('[{"title": "C"}]') == [{"title": "C"}]

    def test_non_dict_entries_filtered_out(self):
        text = '{"decisions": [{"title": "D"}, "not-a-dict", 5]}'
        assert extractor._parse_response_text(text) == [{"title": "D"}]

    def test_garbage_returns_empty_list(self):
        assert extractor._parse_response_text("sorry, I cannot do that") == []


class TestBuildDecision:
    def test_valid_decision(self):
        dec = {
            "title": "Use PostgreSQL",
            "description": "We will use PostgreSQL",
            "rationale": "Mature relational DB",
            "context": "Database selection meeting",
            "decision_type": "technical",
            "status": "active",
            "decision_makers": ["Alice", "Bob"],
            "tags": ["database"],
            "confidence_score": 0.9,
        }
        decision = extractor._build_decision(dec, _document(), source_text="discussion")
        assert decision is not None
        assert decision.title == "Use PostgreSQL"
        assert decision.decision_type == DecisionType.TECHNICAL
        assert decision.status == DecisionStatus.ACTIVE
        assert decision.decision_makers == ["Alice", "Bob"]
        assert decision.tags == ["database"]
        assert decision.source_type == SourceType.SLACK
        assert decision.source_id == "doc_test"
        assert decision.confidence_score == pytest.approx(0.9)
        assert decision.id.startswith("dec_")
        assert decision.prompt_version is not None  # AI-10 provenance

    def test_below_threshold_returns_none(self):
        dec = {"title": "Maybe", "confidence_score": 0.5}
        assert extractor._build_decision(dec, _document(), source_text="x") is None

    def test_non_numeric_confidence_rejected(self):
        dec = {"title": "Bad", "confidence_score": "not-a-number"}
        assert extractor._build_decision(dec, _document(), source_text="x") is None

    def test_confidence_clamped_to_unit_interval(self):
        dec = {"title": "High", "confidence_score": 5.0}
        decision = extractor._build_decision(dec, _document(), source_text="x")
        assert decision is not None
        assert decision.confidence_score == 1.0

    def test_invalid_enum_values_fall_back(self):
        dec = {
            "title": "Odd",
            "decision_type": "nonsense",
            "status": "bogus",
            "confidence_score": 0.9,
        }
        decision = extractor._build_decision(dec, _document(), source_text="x")
        assert decision is not None
        assert decision.decision_type == DecisionType.OTHER
        assert decision.status == DecisionStatus.ACTIVE

    def test_title_truncated_to_200_chars(self):
        dec = {"title": "T" * 500, "confidence_score": 0.9}
        decision = extractor._build_decision(dec, _document(), source_text="x")
        assert decision is not None
        assert len(decision.title) == 200

    def test_pii_redacted_from_source_text(self):
        dec = {"title": "Contact", "confidence_score": 0.9}
        decision = extractor._build_decision(
            dec, _document(), source_text="reach alice@example.com"
        )
        assert decision is not None
        assert "alice@example.com" not in decision.source_text
        assert "[email redacted]" in decision.source_text

    def test_decision_makers_filtered_and_stringified(self):
        dec = {
            "title": "People",
            "confidence_score": 0.9,
            "decision_makers": ["Alice", "", None, 42],
        }
        decision = extractor._build_decision(dec, _document(), source_text="x")
        assert decision is not None
        assert decision.decision_makers == ["Alice", "42"]
