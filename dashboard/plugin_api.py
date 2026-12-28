"""Read only dashboard backend for the nod-cashflow plugin.

Mounted by the dashboard host at /api/plugins/nod-cashflow/.
Standalone testable: only fastapi, sqlite3 and the standard library are used.
DB path resolution order:
1. NC_DB_PATH environment variable, if set.
2. <data root>/plugin-data/nod-cashflow/data.db
   (that was /opt/data/plugin-data/nod-cashflow/data.db on the pilot host).
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query

router = APIRouter()

DEFAULT_DATA_ROOT = Path.home() / "euphoria-v2" / "work" / "spaces-plugins-2026-12-21" / "data"


def data_root() -> Path:
    """Single data root: SPACES_DATA_DIR, else the staging home's data/ dir."""
    override = os.environ.get("SPACES_DATA_DIR")
    return Path(override) if override else DEFAULT_DATA_ROOT


def db_path() -> str:
    env_path = os.environ.get("NC_DB_PATH")
    if env_path:
        return env_path
    return str(data_root() / "plugin-data" / "nod-cashflow" / "data.db")


def connect() -> sqlite3.Connection:
    path = db_path()
    uri = "file:" + str(Path(path)) + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


DECISION_COLUMNS = (
    "id", "title", "status", "detail", "category", "idea", "owner", "date"
)
IDEA_COLUMNS = ("id", "title", "description", "status", "category", "date")
QUESTION_COLUMNS = ("id", "question_text", "answer", "status", "category", "date")


@router.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "db_path": db_path(), "readonly": True}


@router.get("/summary")
def summary() -> dict[str, Any]:
    con = connect()
    try:
        decisions_total = con.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
        ideas_total = con.execute("SELECT COUNT(*) FROM ideas").fetchone()[0]
        questions_total = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        one_liner_raw = con.execute("SELECT value FROM metadata WHERE key='oneLiner'").fetchone()
        one_liner = json.loads(one_liner_raw["value"]) if one_liner_raw else None
        dec_status = _counts(con, "decisions", "status")
        idea_status = _counts(con, "ideas", "status")
        q_status = _counts(con, "questions", "status")
    finally:
        con.close()
    return {
        "ok": True,
        "decisions": int(decisions_total),
        "ideas": int(ideas_total),
        "questions": int(questions_total),
        "oneLiner": one_liner,
        "by_decision_status": dec_status,
        "by_idea_status": idea_status,
        "by_question_status": q_status,
    }


def _counts(conn: sqlite3.Connection, table: str, column: str) -> dict[str, int]:
    rows = conn.execute(
        f"SELECT {column} AS k, COUNT(*) AS n FROM {table} GROUP BY {column}"
    ).fetchall()
    return {str(r["k"]): int(r["n"]) for r in rows}


@router.get("/decisions")
def decisions(
    q: str = Query("", description="Search title, detail, category, owner"),
    status: str = Query(""),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if q:
        like = "%" + q + "%"
        where.append("(title LIKE ? OR detail LIKE ? OR category LIKE ? OR owner LIKE ?)")
        params.extend([like, like, like, like])
    if status:
        where.append("status = ?")
        params.append(status)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    con = connect()
    try:
        total = con.execute(
            "SELECT COUNT(*) FROM decisions" + clause, params
        ).fetchone()[0]
        rows = con.execute(
            "SELECT " + ", ".join(DECISION_COLUMNS) + " FROM decisions"
            + clause + " ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()
    finally:
        con.close()
    items = [{col: row[col] for col in DECISION_COLUMNS} for row in rows]
    return {"ok": True, "total": int(total), "limit": int(limit), "offset": int(offset), "items": items}


@router.get("/ideas")
def ideas(
    q: str = Query("", description="Search title, description, category"),
    status: str = Query(""),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if q:
        like = "%" + q + "%"
        where.append("(title LIKE ? OR description LIKE ? OR category LIKE ?)")
        params.extend([like, like, like])
    if status:
        where.append("status = ?")
        params.append(status)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    con = connect()
    try:
        total = con.execute("SELECT COUNT(*) FROM ideas" + clause, params).fetchone()[0]
        rows = con.execute(
            "SELECT " + ", ".join(IDEA_COLUMNS) + " FROM ideas"
            + clause + " ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()
    finally:
        con.close()
    items = [{col: row[col] for col in IDEA_COLUMNS} for row in rows]
    return {"ok": True, "total": int(total), "limit": int(limit), "offset": int(offset), "items": items}


@router.get("/questions")
def questions(
    q: str = Query("", description="Search question_text, answer, category"),
    status: str = Query(""),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if q:
        like = "%" + q + "%"
        where.append("(question_text LIKE ? OR answer LIKE ? OR category LIKE ?)")
        params.extend([like, like, like])
    if status:
        where.append("status = ?")
        params.append(status)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    con = connect()
    try:
        total = con.execute("SELECT COUNT(*) FROM questions" + clause, params).fetchone()[0]
        rows = con.execute(
            "SELECT " + ", ".join(QUESTION_COLUMNS) + " FROM questions"
            + clause + " ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()
    finally:
        con.close()
    items = [{col: row[col] for col in QUESTION_COLUMNS} for row in rows]
    return {"ok": True, "total": int(total), "limit": int(limit), "offset": int(offset), "items": items}
