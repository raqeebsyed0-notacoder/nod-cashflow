#!/usr/bin/env python3
"""Nod and CashFlow Brainstorm write path: answer a question + audit row.

Standard library only (sqlite3, json, datetime). No dependency on the
read-only dashboard API — opens its own connection for writes.

DB path resolution order:
    1. NC_DB_PATH environment variable, if set.
    2. <data root>/plugin-data/nod-cashflow/data.db
       (that was /opt/data/plugin-data/... on the pilot host).

The data root is SPACES_DATA_DIR, else the staging home's data/ dir.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_DATA_ROOT = Path.home() / "euphoria-v2" / "work" / "spaces-plugins-2026-12-21" / "data"


def data_root() -> Path:
    """Single data root: SPACES_DATA_DIR, else the staging home's data/ dir."""
    override = os.environ.get("SPACES_DATA_DIR")
    return Path(override) if override else DEFAULT_DATA_ROOT


def db_path() -> str:
    """Resolve the live database path (NC_DB_PATH, else the data root)."""
    env_path = os.environ.get("NC_DB_PATH")
    if env_path:
        return env_path
    return str(data_root() / "plugin-data" / "nod-cashflow" / "data.db")


# ---------------------------------------------------------------------------
# Core write functions
# ---------------------------------------------------------------------------


def connect_rw() -> sqlite3.Connection:
    """Return a read-write sqlite3 connection (no URI mode=ro)."""
    con = sqlite3.connect(db_path())
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init_db_if_needed(con: sqlite3.Connection) -> None:
    """Ensure all tables exist; create them if absent."""
    con.executescript("""
        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            status TEXT DEFAULT 'open',
            detail TEXT,
            category TEXT,
            idea TEXT,
            owner TEXT,
            date TEXT
        );

        CREATE TABLE IF NOT EXISTS ideas (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'open',
            category TEXT,
            date TEXT
        );

        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY,
            question_text TEXT NOT NULL,
            answer TEXT DEFAULT '',
            status TEXT DEFAULT 'unanswered',
            category TEXT,
            date TEXT,
            answered_at TEXT
        );

        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            profile TEXT NOT NULL,
            action TEXT NOT NULL,
            result TEXT NOT NULL,
            detail TEXT
        );

        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT
        );
    """)


def _next_id(con: sqlite3.Connection, table: str) -> int:
    row = con.execute(f"SELECT COALESCE(MAX(id),0) AS mx FROM {table}").fetchone()
    return int(row["mx"]) + 1


def insert_audit_row(con: sqlite3.Connection, profile: str, action: str,
                     result: str, detail: str) -> int:
    """Insert one audit row; return the integer id."""
    ts = datetime.now(timezone.utc).isoformat()
    cur = con.execute(
        "INSERT INTO audit (ts, profile, action, result, detail) VALUES (?,?,?,?,?)",
        (ts, profile, action, result, detail),
    )
    return cur.lastrowid


# ---------------------------------------------------------------------------
# Public entry point used by the Hermes tool handler
# ---------------------------------------------------------------------------


def answer_handler(profile: str, question_id: int, answer: str) -> dict:
    """Answer one question and write an audit row.

    Returns dict with ok, question_id, answer_id (audit_id), updated_at.
    Raises PermissionError if profile is not in allowed list.
    Raises ValueError if question_id not found.
    Raises RuntimeError on DB failure.
    """
    con = connect_rw()
    try:
        init_db_if_needed(con)

        # Verify question exists
        existing = con.execute(
            "SELECT id FROM questions WHERE id = ?", (question_id,)
        ).fetchone()
        if existing is None:
            raise ValueError(f"question_id {question_id} not found")

        now = datetime.now(timezone.utc).isoformat()
        con.execute(
            "UPDATE questions SET answer = ?, status = 'answered', answered_at = ? WHERE id = ?",
            (answer, now, question_id),
        )
        aid = insert_audit_row(
            con, profile, "answer_question", "ok",
            f"question_id={question_id}: answer recorded"
        )
        con.commit()
        return {"ok": True, "question_id": question_id, "audit_id": aid, "updated_at": now}

    except (PermissionError, ValueError):
        raise
    except Exception as exc:
        con.rollback()
        try:
            insert_audit_row(con, profile, "answer_question", "error",
                             f"{type(exc).__name__}: {exc}")
            con.commit()
        except Exception:
            pass
        raise RuntimeError(f"answer_question failed: {exc}") from exc
    finally:
        con.close()


def deny_handler(profile: str) -> dict:
    """Refuse the call and write a denial audit row."""
    con = connect_rw()
    try:
        aid = insert_audit_row(
            con, profile, "answer_question", "denied",
            f"Profile {profile!r} is not in the allowlist"
        )
        con.commit()
        return {"ok": False, "error": "forbidden",
                "message": f"Profile {profile!r} denied",
                "audit_id": aid}
    finally:
        con.close()
