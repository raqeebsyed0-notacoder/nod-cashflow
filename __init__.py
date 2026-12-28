"""nod-cashflow - Nod and CashFlow Brainstorm Space.

Decision board views plus a profile-gated local answer action with audit rows.

The tool is gated by plugin.yaml config; see allowed_profiles field.
No outbound calls; no service restart; no cron.
Writes only to <data root>/plugin-data/nod-cashflow/data.db (SPACES_DATA_DIR, else the staging home's data/ dir).
"""
from __future__ import annotations

import os
from pathlib import Path

from .write import answer_handler, deny_handler


def _load_config() -> dict:
    """Read plugin.yaml and extract allowed profiles."""
    yaml_path = Path(__file__).resolve().parent / "plugin.yaml"
    allowed = None

    if yaml_path.exists():
        try:
            with open(yaml_path, encoding="utf-8") as fh:
                content = fh.read()
            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith("allowed_profiles"):
                    import json
                    raw = stripped.split(":", 1)[1].strip()
                    if not raw or raw == "[]":
                        allowed = []
                    else:
                        allowed = json.loads(raw)
                    break
        except Exception:
            pass

    return {"allowed_profiles": allowed or ["default"]}


_config = None


def get_config() -> dict:
    global _config
    if _config is None:
        _config = _load_config()
    return _config


def register(ctx) -> None:
    """Register the answer_question tool with per-profile allow/deny.

    Allowed profiles are read from plugin.yaml under allowed_profiles:.
    Only the default profile may call answer_question.
    Every other profile receives a denied audit row instead.
    """
    config = get_config()
    allowed = config["allowed_profiles"]

    def handler(args: dict, **_kw):
        """answer_question tool: answer a question if profile is allowed."""
        args = args or {}
        question_id = args.get("question_id", 0)
        answer_text = args.get("answer", "")
        profile = ctx.profile_name
        if profile not in allowed:
            result = deny_handler(profile)
            return result

        return answer_handler(
            profile=profile,
            question_id=int(question_id),
            answer=answer_text,
        )

    ctx.register_tool(
        name="answer_question",
        toolset="nod_cashflow",
        schema={
            "name": "answer_question",
            "description": "Answer a question in the Nod and CashFlow Brainstorm board (default profile only; denied profiles get an audit row).",
            "parameters": {
                "type": "object",
                "properties": {
                    "question_id": {
                        "type": "integer",
                        "description": "The id of the question to answer."
                    },
                    "answer": {
                        "type": "string",
                        "description": "The answer text."
                    },
                },
                "required": ["question_id", "answer"],
            },
        },
        handler=handler,
        description="Answer a question on the Nod and CashFlow decision board.",
        emoji="💡",
    )
