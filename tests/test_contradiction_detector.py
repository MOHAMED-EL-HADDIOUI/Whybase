"""Tests for detector/contradiction_detector.py — helpers, cache, pair
selection. No LLM calls."""

from datetime import datetime, timezone

import pytest

from config import config
from detector import contradiction_detector as detector_module
from detector.contradiction_detector import ContradictionDetector, _parse_created_at
from models.decision import Decision, DecisionType, SourceType


@pytest.fixture
def detector():
    """The shared module singleton (constructed against the temp store)."""
    from detector.contradiction_detector import detector as shared_detector

    return shared_detector


def _decision(decision_id: str, title: str = "Some decision") -> Decision:
    return Decision(
        id=decision_id,
        title=title,
        description="desc",
        rationale="why",
        context="ctx",
        decision_type=DecisionType.TECHNICAL,
        source_type=SourceType.SLACK,
        source_id="src",
        source_text="text",
        confidence_score=0.9,
    )


class TestPairKey:
    def test_order_independent(self):
        assert ContradictionDetector._pair_key("a", "b") == \
            ContradictionDetector._pair_key("b", "a")

    def test_format(self):
        assert ContradictionDetector._pair_key("a", "b") == "a|b"


class TestGenerateContradictionId:
    def test_order_independent(self, detector):
        assert detector._generate_contradiction_id("d1", "d2") == \
            detector._generate_contradiction_id("d2", "d1")

    def test_format(self, detector):
        cid = detector._generate_contradiction_id("d1", "d2")
        assert cid.startswith("cont_")
        suffix = cid[len("cont_"):]
        assert len(suffix) == 12
        int(suffix, 16)  # must be hexadecimal

    def test_deterministic(self, detector):
        assert detector._generate_contradiction_id("x", "y") == \
            detector._generate_contradiction_id("x", "y")

    def test_different_pairs_differ(self, detector):
        assert detector._generate_contradiction_id("a", "b") != \
            detector._generate_contradiction_id("a", "c")


class TestParseLlmResponse:
    def test_dict_json(self, detector):
        result = detector._parse_llm_response(
            '{"has_contradiction": true, "confidence_score": 0.9}'
        )
        assert result == {"has_contradiction": True, "confidence_score": 0.9}

    def test_fenced_json(self, detector):
        text = '```json\n{"has_contradiction": false}\n```'
        assert detector._parse_llm_response(text)["has_contradiction"] is False

    def test_garbage_returns_none(self, detector):
        # Unparseable verdicts must surface as failures (None -> the caller
        # raises and the pair is retried next run), never as "no conflict".
        assert detector._parse_llm_response("I don't know") is None

    def test_non_dict_json_returns_none(self, detector):
        assert detector._parse_llm_response("[1, 2]") is None


class TestParseCreatedAt:
    def test_datetime_passthrough(self):
        dt = datetime(2024, 1, 1, tzinfo=timezone.utc)
        assert _parse_created_at(dt) is dt

    def test_iso_string(self):
        parsed = _parse_created_at("2024-01-01T00:00:00+00:00")
        assert parsed.year == 2024
        assert parsed.tzinfo is not None

    def test_garbage_returns_aware_now(self):
        result = _parse_created_at("not a date")
        assert isinstance(result, datetime)
        assert result.tzinfo is not None

    def test_none_returns_aware_now(self):
        result = _parse_created_at(None)
        assert isinstance(result, datetime)
        assert result.tzinfo is not None


class TestPairCache:
    def test_remember_and_load_roundtrip(self, detector):
        detector._remember_pair("k1|k2", "cont_abc")
        cache = detector._load_pair_cache()
        assert cache["k1|k2"]["cont"] == "cont_abc"

    def test_remember_none_verdict(self, detector):
        detector._remember_pair("k3|k4", None)
        cache = detector._load_pair_cache()
        assert cache["k3|k4"]["cont"] is None


class TestCandidatePairs:
    def test_filters_self_dissimilar_and_unknown(self, detector, monkeypatch):
        monkeypatch.setattr(config, "contradiction_similarity_prefilter", 0.35)

        d1 = _decision("dec_1")
        d2 = _decision("dec_2")
        decisions_by_id = {d1.id: d1, d2.id: d2}

        def fake_find_related(decision, n_results=20):
            if decision.id == "dec_1":
                return [
                    {"id": "dec_1", "similarity": 0.99},  # self — skipped
                    {"id": "dec_2", "similarity": 0.9},   # kept
                    {"id": "dec_9", "similarity": 0.95},  # not in map — skipped
                    {"id": "dec_2", "similarity": 0.1},   # below threshold
                ]
            return [{"id": "dec_1", "similarity": 0.8}]

        monkeypatch.setattr(
            detector_module.vector_store, "find_related_decisions", fake_find_related
        )

        pairs = detector._candidate_pairs(decisions_by_id)
        assert pairs == {("dec_1", "dec_2"), ("dec_2", "dec_1")}
