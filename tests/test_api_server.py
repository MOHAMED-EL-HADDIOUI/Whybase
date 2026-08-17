"""Tests for api_server.py — route contracts, auth (SW-01), rate
limiting (SW-15). No LLM calls.

The TestClient is created WITHOUT the context manager so the app
lifespan never fires (the shutdown hook would close the shared
state_store singleton used by every other test module).
"""

import pytest
from fastapi.testclient import TestClient

import api_server
from config import config
from models.decision import Contradiction, ContradictionSeverity

client = TestClient(api_server.app)

_MANUAL = []


@pytest.fixture(autouse=True)
def _isolate_api_state(monkeypatch):
    """Reset every piece of module-level API state around each test."""
    monkeypatch.setattr(config, "api_key", None)
    api_server._rate_buckets.clear()
    api_server.contradiction_store.clear()
    api_server.ingestion_status["running"] = False
    api_server.ingestion_status["last_run"] = None
    api_server.ingestion_status["last_success"] = None
    api_server.ingestion_status["items_processed"] = 0
    api_server.ingestion_status["errors"] = []
    yield
    api_server._rate_buckets.clear()
    api_server.contradiction_store.clear()
    api_server.ingestion_status["running"] = False
    api_server.ingestion_status["errors"] = []


@pytest.fixture
def manual_decision():
    """POST one manual decision; DELETE it during teardown."""
    resp = client.post("/api/decisions", json={
        "title": "Adopt pytest fixtures",
        "description": "Standardize test setup with fixtures",
        "context": "Test infrastructure meeting",
        "decision_type": "technical",
        "status": "active",
        "decision_makers": ["Alice", "Bob"],
        "tags": ["testing"],
    })
    assert resp.status_code == 200
    decision_id = resp.json()["id"]
    _MANUAL.append(decision_id)
    yield decision_id
    client.delete(f"/api/decisions/{decision_id}")
    _MANUAL.remove(decision_id)


def _contradiction(cid: str = "cont_test0001") -> Contradiction:
    return Contradiction(
        id=cid,
        decision_1_id="dec_x",
        decision_2_id="dec_y",
        conflict_description="Directly opposing choices",
        conflict_type="direct_contradiction",
        severity=ContradictionSeverity.HIGH,
        confidence_score=0.9,
    )


class TestHealthAndSystem:
    def test_health(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "healthy"
        assert isinstance(body["decisions_count"], int)

    def test_system_status(self):
        body = client.get("/api/system").json()
        assert body["llm_available"] is False  # no valid key in tests
        assert body["degraded_reason"]  # AI-15: degradation is visible
        assert body["embeddings"] == "local"
        assert "query_synthesis" in body["prompt_versions"]
        assert "contradiction_detection" in body["prompt_versions"]
        assert "decision_confidence" in body["thresholds"]
        assert "slack" in body["sources"]

    def test_statistics_shape(self):
        body = client.get("/api/statistics").json()
        assert set(body) == {
            "total_decisions", "by_type", "by_status", "by_source",
        }
        assert isinstance(body["total_decisions"], int)


class TestQuery:
    def test_query_reports_degradation(self):
        resp = client.post(
            "/api/query", json={"question": "Why did we choose pytest?"}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["llm_synthesized"] is False
        assert body["degraded"] is True
        assert body["degraded_reason"]


class TestDecisionsCRUD:
    def test_create_and_get_roundtrip(self, manual_decision):
        resp = client.get(f"/api/decisions/{manual_decision}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["title"] == "Adopt pytest fixtures"
        assert body["context"] == "Test infrastructure meeting"  # SW-06
        # SW-08: decision_makers survives the metadata round-trip as a list
        assert body["decision_makers"] == ["Alice", "Bob"]
        assert isinstance(body["confidence_score"], float)

    def test_manual_id_format(self, manual_decision):
        assert manual_decision.startswith("manual_")

    def test_get_unknown_returns_404(self):
        assert client.get("/api/decisions/dec_nope").status_code == 404

    def test_list_pagination_contract(self, manual_decision):
        body = client.get("/api/decisions", params={"limit": 50}).json()
        assert set(body) == {"decisions", "total", "limit", "offset"}
        assert body["limit"] == 50
        assert body["total"] >= 1

    def test_list_limit_clamped_to_200(self, manual_decision):
        body = client.get("/api/decisions", params={"limit": 500}).json()
        assert body["limit"] == 200

    def test_search_path_returns_decisions_and_total_only(self, manual_decision):
        body = client.get(
            "/api/decisions",
            params={"q": "pytest fixtures", "limit": 5},
        ).json()
        assert set(body) == {"decisions", "total"}

    def test_delete(self):
        resp = client.post("/api/decisions", json={"title": "Throwaway"})
        decision_id = resp.json()["id"]
        assert client.delete(f"/api/decisions/{decision_id}").json() == {
            "status": "deleted",
            "id": decision_id,
            "contradictions_pruned": 0,
        }
        assert client.get(f"/api/decisions/{decision_id}").status_code == 404

    def test_delete_unknown_returns_404(self):
        assert client.delete("/api/decisions/dec_nope").status_code == 404

    def test_delete_by_unknown_source_type_returns_400(self):
        assert client.delete(
            "/api/decisions/source-type/carrier_pigeon"
        ).status_code == 400

    def test_delete_by_unknown_source_returns_404(self):
        assert client.delete(
            "/api/decisions/source/never_ingested_source"
        ).status_code == 404

    def test_related_unknown_returns_404(self):
        assert client.get(
            "/api/decisions/dec_nope/related"
        ).status_code == 404

    def test_related_shape(self, manual_decision):
        body = client.get(f"/api/decisions/{manual_decision}/related").json()
        assert set(body) == {"related", "total"}
        assert all(r["id"] != manual_decision for r in body["related"])

    def test_timeline_unknown_returns_404(self):
        assert client.get(
            "/api/decisions/dec_nope/timeline"
        ).status_code == 404

    def test_timeline_shape(self, manual_decision):
        body = client.get(f"/api/decisions/{manual_decision}/timeline").json()
        assert set(body) == {"timeline", "total"}
        targets = [e for e in body["timeline"] if e["is_target"]]
        assert len(targets) == 1
        assert targets[0]["id"] == manual_decision


class TestContradictions:
    def test_list_empty(self):
        body = client.get("/api/contradictions").json()
        assert body == {"contradictions": [], "total": 0}

    def test_list_seeded(self):
        api_server.contradiction_store["cont_test0001"] = _contradiction()
        body = client.get("/api/contradictions").json()
        assert body["total"] == 1
        assert body["contradictions"][0]["id"] == "cont_test0001"
        assert body["contradictions"][0]["severity"] == "high"

    def test_detail_includes_missing_decisions_as_none(self):
        api_server.contradiction_store["cont_test0001"] = _contradiction()
        resp = client.get("/api/contradictions/cont_test0001")
        assert resp.status_code == 200
        body = resp.json()
        assert body["decision_1"] is None  # dec_x not in the store
        assert body["decision_2"] is None

    def test_detail_unknown_returns_404(self):
        assert client.get("/api/contradictions/cont_nope").status_code == 404

    def test_check_refuses_to_run_when_ingestion_active(self):
        api_server.ingestion_status["running"] = True
        assert client.post(
            "/api/contradictions/check"
        ).json() == {"status": "already_running"}

    def test_resolve_sets_notes_prefix(self):
        api_server.contradiction_store["cont_test0001"] = _contradiction()
        resp = client.post(
            "/api/contradictions/cont_test0001/resolve",
            json={"action": "resolve", "notes": "Second decision wins"},
        )
        assert resp.json() == {
            "status": "resolved",
            "id": "cont_test0001",
            "action": "resolve",
        }
        stored = api_server.contradiction_store["cont_test0001"]
        assert stored.resolved is True
        assert stored.resolution_notes.startswith("Marked as resolved: ")

    def test_dismiss_action_prefix(self):
        api_server.contradiction_store["cont_test0002"] = _contradiction(
            "cont_test0002"
        )
        client.post(
            "/api/contradictions/cont_test0002/resolve",
            json={"action": "dismiss"},
        )
        notes = api_server.contradiction_store[
            "cont_test0002"
        ].resolution_notes
        assert notes.startswith("Dismissed: ")

    def test_resolve_unknown_returns_404(self):
        resp = client.post(
            "/api/contradictions/cont_nope/resolve", json={"action": "resolve"}
        )
        assert resp.status_code == 404

    def test_resolve_invalid_action_returns_422(self):
        api_server.contradiction_store["cont_test0001"] = _contradiction()
        resp = client.post(
            "/api/contradictions/cont_test0001/resolve",
            json={"action": "explode"},
        )
        assert resp.status_code == 422
        assert "action must be one of" in resp.json()["detail"]

    def test_resolved_filter(self):
        api_server.contradiction_store["cont_test0001"] = _contradiction()
        client.post(
            "/api/contradictions/cont_test0001/resolve",
            json={"action": "resolve"},
        )
        open_body = client.get("/api/contradictions").json()
        assert open_body["total"] == 0
        resolved_body = client.get(
            "/api/contradictions", params={"resolved": "true"}
        ).json()
        assert resolved_body["total"] == 1


class TestContradictionCascadeOnDelete:
    """Deleting a decision must remove contradictions that reference it,
    so the store never holds orphaned records with dangling decision links."""

    def test_delete_decision_prunes_its_contradiction(self):
        resp = client.post("/api/decisions", json={"title": "Cascade victim"})
        decision_id = resp.json()["id"]
        api_server.contradiction_store["cont_cascade01"] = _contradiction(
            "cont_cascade01"
        )
        # Point one side of the seeded contradiction at the live decision.
        api_server.contradiction_store["cont_cascade01"].decision_1_id = decision_id

        del_resp = client.delete(f"/api/decisions/{decision_id}").json()
        assert del_resp["contradictions_pruned"] == 1
        assert "cont_cascade01" not in api_server.contradiction_store

    def test_delete_decision_leaves_unrelated_contradiction(self):
        resp = client.post("/api/decisions", json={"title": "Unrelated victim"})
        decision_id = resp.json()["id"]
        api_server.contradiction_store["cont_keep00001"] = _contradiction(
            "cont_keep00001"
        )
        # The contradiction references only dec_x/dec_y, not this decision.

        del_resp = client.delete(f"/api/decisions/{decision_id}").json()
        assert del_resp["contradictions_pruned"] == 0
        assert "cont_keep00001" in api_server.contradiction_store

    def test_delete_decision_with_no_contradictions_prunes_none(self):
        resp = client.post("/api/decisions", json={"title": "Lonely"})
        decision_id = resp.json()["id"]
        del_resp = client.delete(f"/api/decisions/{decision_id}").json()
        assert del_resp["contradictions_pruned"] == 0


class TestFeedback:
    def test_record_and_list(self):
        resp = client.post("/api/feedback", json={
            "question": "Why pytest?",
            "answer": "Because fixtures.",
            "rating": 5,
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "recorded"
        assert resp.json()["rating"] == 5

        listed = client.get("/api/feedback").json()
        assert listed["total"] >= 1
        assert listed["feedback"][0]["question"] == "Why pytest?"

    def test_invalid_rating_rejected(self):
        assert client.post(
            "/api/feedback", json={"question": "x", "answer": "y", "rating": 9}
        ).status_code == 422


class TestSources:
    @pytest.fixture(autouse=True)
    def _no_optional_integrations(self, monkeypatch):
        monkeypatch.setattr(config, "slack_bot_token", None)
        monkeypatch.setattr(config, "google_credentials_path", None)

    def test_sources_listed(self):
        body = client.get("/api/sources").json()
        assert len(body["sources"]) == 3
        names = {s["name"] for s in body["sources"]}
        assert names == {"Slack", "Google Docs", "Meeting Transcripts"}
        transcripts = next(
            s for s in body["sources"] if s["name"] == "Meeting Transcripts"
        )
        assert transcripts["connected"] is True
        assert transcripts["status"] == "ready"

    def test_sync_transcripts(self):
        body = client.post("/api/sources/transcripts/sync").json()
        assert body == {
            "status": "started",
            "source": "transcripts",
            "full_reindex": False,
        }

    def test_sync_meetings_alias(self):
        assert client.post(
            "/api/sources/meetings/sync"
        ).json()["source"] == "transcripts"

    def test_sync_google_docs_reports_not_configured(self):
        client.post("/api/sources/google/sync")
        errors = api_server.ingestion_status["errors"]
        assert any("Google Docs not configured" in e for e in errors)

    def test_sync_unknown_returns_404(self):
        assert client.post("/api/sources/fax_machine/sync").status_code == 404

    def test_sync_refuses_when_already_running(self):
        api_server.ingestion_status["running"] = True
        assert client.post(
            "/api/sources/transcripts/sync"
        ).json() == {"status": "already_running"}

    def test_ingestion_status_shape(self):
        body = client.get("/api/ingestion/status").json()
        assert "running" in body
        assert "errors" in body


class TestKnowledgeGaps:
    def test_flags_missing_rationale(self, manual_decision):
        body = client.get("/api/knowledge-gaps").json()
        assert body["decisions_scanned"] >= 1
        gap_types = {
            (g["decision_id"], g["type"]) for g in body["gaps"]
        }
        # The fixture decision has an empty rationale.
        assert (manual_decision, "missing_rationale") in gap_types


class TestAuth:
    """SW-01: bearer-token auth gates every write method."""

    @pytest.fixture(autouse=True)
    def _enable_auth(self, monkeypatch):
        monkeypatch.setattr(config, "api_key", "test-secret")

    def test_write_without_key_rejected(self):
        resp = client.post(
            "/api/decisions", json={"title": "Blocked by auth"}
        )
        assert resp.status_code == 401
        assert "Missing or invalid API key" in resp.json()["detail"]

    def test_write_with_wrong_key_rejected(self):
        resp = client.post(
            "/api/decisions",
            json={"title": "Blocked"},
            headers={"Authorization": "Bearer wrong-key"},
        )
        assert resp.status_code == 401

    def test_write_with_correct_key_accepted(self):
        resp = client.post(
            "/api/decisions",
            json={"title": "Authenticated decision"},
            headers={"Authorization": "Bearer test-secret"},
        )
        assert resp.status_code == 200
        client.delete(
            f"/api/decisions/{resp.json()['id']}",
            headers={"Authorization": "Bearer test-secret"},
        )

    def test_reads_remain_open(self):
        assert client.get("/api/decisions").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/api/system").status_code == 200

    def test_delete_requires_key(self):
        assert client.delete(
            "/api/decisions/dec_whatever"
        ).status_code == 401


class TestRateLimit:
    """SW-15: sliding-window per-client rate limiting."""

    @pytest.fixture(autouse=True)
    def _tight_limit(self, monkeypatch):
        monkeypatch.setattr(config, "rate_limit_requests", 3)
        monkeypatch.setattr(config, "rate_limit_window_seconds", 60)
        api_server._rate_buckets.clear()

    def test_excess_requests_get_429(self):
        for _ in range(3):
            assert client.get("/health").status_code == 200
        resp = client.get("/health")
        assert resp.status_code == 429
        assert "Rate limit exceeded" in resp.json()["detail"]
