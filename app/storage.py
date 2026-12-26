"""Persistence for agent runs.

Mirrors the Sage project's pattern: a SQLite-backed store for local
development and tests, and a Zoho Catalyst Data Store-backed store for
production, selected by which environment variables are present.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class RunStore(ABC):
    @abstractmethod
    def save_run(self, run: Dict[str, Any]) -> str:
        ...

    @abstractmethod
    def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        ...

    @abstractmethod
    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        ...


class SQLiteRunStore(RunStore):
    def __init__(self, path: str = "relay.db"):
        self._path = path
        self._init_db()

    def _conn(self):
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    ticket_text TEXT NOT NULL,
                    ticket_type TEXT,
                    retry_count INTEGER,
                    review_passed INTEGER,
                    final_reply TEXT,
                    trace_json TEXT,
                    created_at REAL
                )
                """
            )

    def save_run(self, run: Dict[str, Any]) -> str:
        run_id = str(uuid.uuid4())
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO runs (id, ticket_text, ticket_type, retry_count, review_passed, "
                "final_reply, trace_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    run.get("ticket_text", ""),
                    run.get("ticket_type"),
                    run.get("retry_count", 0),
                    None if run.get("review_passed") is None else (1 if run.get("review_passed") else 0),
                    run.get("final_reply"),
                    json.dumps(run.get("trace", [])),
                    time.time(),
                ),
            )
        return run_id

    def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    @staticmethod
    def _row_to_dict(row) -> Dict[str, Any]:
        d = dict(row)
        d["trace"] = json.loads(d.pop("trace_json", "[]") or "[]")
        rp = d.get("review_passed")
        d["review_passed"] = None if rp is None else bool(rp)
        return d


class CatalystRunStore(RunStore):
    """Backed by a Zoho Catalyst Data Store table named 'runs'.

    Uses the official zcatalyst-sdk. When the app runs as a deployed
    AppSail app, zcatalyst_sdk.initialize_app() picks up credentials from
    the execution environment automatically (no keys to manage).
    """

    TABLE_NAME = "runs"

    def __init__(self):
        import zcatalyst_sdk

        self._app = zcatalyst_sdk.initialize_app()
        self._table = self._app.datastore().table(self.TABLE_NAME)

    def save_run(self, run: Dict[str, Any]) -> str:
        review_passed = run.get("review_passed")
        row = self._table.insert_row(
            {
                "ticket_text": run.get("ticket_text", ""),
                "ticket_type": run.get("ticket_type") or "",
                "retry_count": run.get("retry_count", 0),
                "review_passed": "" if review_passed is None else ("true" if review_passed else "false"),
                "final_reply": run.get("final_reply") or "",
                "trace_json": json.dumps(run.get("trace", [])),
            }
        )
        return str(row["ROWID"])

    def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        result = self._table.get_paged_rows(max_rows=max(limit, 50))
        rows = [self._row_to_dict(r) for r in result.get("data", [])]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return rows[:limit]

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        try:
            row = self._table.get_row(run_id)
        except Exception:
            return None
        return self._row_to_dict(row) if row else None

    @staticmethod
    def _row_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        rp = row.get("review_passed")
        return {
            "id": str(row.get("ROWID")),
            "ticket_text": row.get("ticket_text", ""),
            "ticket_type": row.get("ticket_type") or None,
            "retry_count": int(row.get("retry_count") or 0),
            "review_passed": None if rp in (None, "") else (rp == "true"),
            "final_reply": row.get("final_reply") or None,
            "trace": json.loads(row.get("trace_json") or "[]"),
            "created_at": row.get("CREATEDTIME"),
        }


def get_default_store() -> RunStore:
    """Zoho Catalyst Data Store in production (when the SDK can initialize
    from the AppSail execution environment); SQLite everywhere else, e.g.
    local development and tests."""
    if os.environ.get("RELAY_FORCE_SQLITE"):
        return SQLiteRunStore(os.environ.get("RELAY_DB_PATH", "relay.db"))
    try:
        return CatalystRunStore()
    except Exception:
        return SQLiteRunStore(os.environ.get("RELAY_DB_PATH", "relay.db"))
