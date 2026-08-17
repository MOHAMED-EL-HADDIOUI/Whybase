"""Durable key-value state store backed by SQLite.

Fixes SW-02: contradiction store, ingestion status, Slack watermarks and
processed-document markers previously lived in module-level dicts and were
lost on every process restart. This store persists them to a small SQLite
database next to the Chroma data directory.

Usage:
    from storage.state_store import state_store

    state_store.save_json("contradictions", {"cont_x": {...}})
    state_store.load_json("contradictions", {})
    state_store.set_kv("slack_watermark", "C123", "1699900000.000100")
"""

import json
import logging
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional

from config import config

logger = logging.getLogger(__name__)


class StateStore:
    """Thread-safe SQLite-backed key-value store for durable agent state."""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = os.path.join(config.chroma_persist_directory, "state.db")
        self.db_path = db_path

        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        logger.info(f"Initialized state store at: {self.db_path}")

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kv (
                    namespace TEXT NOT NULL,
                    key       TEXT NOT NULL,
                    value     TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (namespace, key)
                )
                """
            )

    # ------------------------------------------------------------------ kv --

    def set_kv(self, namespace: str, key: str, value: str) -> None:
        """Insert or update a single value."""
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO kv (namespace, key, value, updated_at)
                VALUES (?, ?, ?, datetime('now'))
                ON CONFLICT(namespace, key)
                DO UPDATE SET value = excluded.value,
                              updated_at = excluded.updated_at
                """,
                (namespace, key, value),
            )

    def get_kv(self, namespace: str, key: str, default: Optional[str] = None) -> Optional[str]:
        """Read a single value."""
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM kv WHERE namespace = ? AND key = ?",
                (namespace, key),
            ).fetchone()
        return row["value"] if row else default

    def delete_kv(self, namespace: str, key: str) -> None:
        """Delete a single value."""
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM kv WHERE namespace = ? AND key = ?",
                (namespace, key),
            )

    def get_namespace(self, namespace: str) -> Dict[str, str]:
        """Return all key/value pairs in a namespace."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT key, value FROM kv WHERE namespace = ?", (namespace,)
            ).fetchall()
        return {row["key"]: row["value"] for row in rows}

    def delete_namespace(self, namespace: str) -> None:
        """Delete an entire namespace."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM kv WHERE namespace = ?", (namespace,))

    # --------------------------------------------------------------- json --

    def save_json(self, namespace: str, key: str, value: Any) -> None:
        """Serialize ``value`` as JSON and store it."""
        self.set_kv(namespace, key, json.dumps(value, default=str))

    def load_json(self, namespace: str, key: str, default: Any = None) -> Any:
        """Load a JSON value; return ``default`` when missing or corrupt."""
        raw = self.get_kv(namespace, key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning(f"Corrupt JSON in state store: {namespace}/{key}")
            return default

    # ------------------------------------------------------- contradictions --

    def save_contradictions(self, contradictions_by_id: Dict[str, Dict[str, Any]]) -> None:
        """Persist the full contradiction map (id -> serialized model)."""
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM kv WHERE namespace = 'contradictions'"
            )
            for cid, data in contradictions_by_id.items():
                self._conn.execute(
                    """
                    INSERT INTO kv (namespace, key, value, updated_at)
                    VALUES ('contradictions', ?, ?, datetime('now'))
                    """,
                    (cid, json.dumps(data, default=str)),
                )

    def load_contradictions(self) -> Dict[str, Dict[str, Any]]:
        """Load all persisted contradictions as raw dicts."""
        result: Dict[str, Dict[str, Any]] = {}
        for key, raw in self.get_namespace("contradictions").items():
            try:
                result[key] = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning(f"Skipping corrupt contradiction entry: {key}")
        return result

    # ------------------------------------------------------ watermarks/seen --

    def set_watermark(self, source: str, key: str, value: str) -> None:
        """Persist an incremental-sync cursor (e.g. Slack channel ts watermark)."""
        self.set_kv(f"watermark:{source}", key, value)

    def get_watermark(self, source: str, key: str) -> Optional[str]:
        return self.get_kv(f"watermark:{source}", key)

    def is_processed(self, source: str, key: str) -> bool:
        """Check whether a document/message was already processed."""
        return self.get_kv(f"processed:{source}", key) is not None

    def mark_processed(self, source: str, key: str) -> None:
        self.set_kv(f"processed:{source}", key, "1")

    # ------------------------------------------------------- ingestion run --

    def save_ingestion_status(self, status: Dict[str, Any]) -> None:
        """Persist ingestion/contradiction-check run status."""
        self.save_json("ingestion", "status", status)

    def load_ingestion_status(self) -> Dict[str, Any]:
        return self.load_json("ingestion", "status", {})

    # -------------------------------------------------------------- tokens --

    def bump_tokens(self, component: str, prompt_tokens: int, completion_tokens: int,
                    total_tokens: int) -> None:
        """Accumulate LLM token usage per component."""
        namespace = "tokens"
        current = self.load_json(namespace, component, {
            "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0,
        })
        current["prompt_tokens"] += prompt_tokens
        current["completion_tokens"] += completion_tokens
        current["total_tokens"] += total_tokens
        current["calls"] += 1
        self.save_json(namespace, component, current)

    def get_token_usage(self) -> Dict[str, Any]:
        """Return per-component and aggregate token usage."""
        by_component = {
            key: json.loads(value)
            for key, value in self.get_namespace("tokens").items()
        }
        total = sum(v.get("total_tokens", 0) for v in by_component.values())
        calls = sum(v.get("calls", 0) for v in by_component.values())
        return {"by_component": by_component, "total_tokens": total, "total_calls": calls}

    # ------------------------------------------------------------ feedback --

    def record_feedback(self, feedback: Dict[str, Any]) -> None:
        """Append a user-feedback record (auto-increment id)."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(CAST(key AS INTEGER)), 0) AS max_id FROM kv "
                "WHERE namespace = 'feedback'"
            ).fetchone()
            next_id = row["max_id"] + 1
            feedback["id"] = next_id
            self._conn.execute(
                """
                INSERT INTO kv (namespace, key, value, updated_at)
                VALUES ('feedback', ?, ?, datetime('now'))
                """,
                (str(next_id), json.dumps(feedback, default=str)),
            )

    def list_feedback(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Return feedback records, newest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT value FROM kv WHERE namespace = 'feedback' "
                "ORDER BY CAST(key AS INTEGER) DESC LIMIT ?",
                (limit,),
            ).fetchall()
        records = []
        for row in rows:
            try:
                records.append(json.loads(row["value"]))
            except json.JSONDecodeError:
                continue
        return records

    def close(self) -> None:
        with self._lock:
            self._conn.close()


# Global state store instance
state_store = StateStore()
