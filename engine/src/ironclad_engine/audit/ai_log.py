"""Stage 5b - a permanent record of every AI request.

One row per request in public.ai_audit (supabase/migrations/0004):
when, who (filled in by the database), which AI and AI instructions,
which rules and knowledge-base versions, the safety level, the illnesses
listed, what the AI wrote, what the checks removed, or the error.

NO PATIENT TEXT is stored: `input_sha256` is a fingerprint of exactly
what was sent to the AI.

Saving must never stop a patient check. If the record cannot be saved,
the check still returns, with a note saying the record was not saved.
"""
from __future__ import annotations

from typing import Any, Optional

from ..ai.assistant import PROMPT_VERSION, AiRun
from ..api import supabase_rest as sb
from ..differential.engine import Differential
from ..safety.rules import RULES_VERSION, Assessment

TABLE_PATH = "/rest/v1/ai_audit"


def build_record(run: AiRun, assessment: Assessment,
                 differential: Optional[Differential]) -> dict[str, Any]:
    """The row to save. Only versions, ids, the AI's answer and a fingerprint."""
    removed = (run.answer or {}).get("checks", {}).get("removed", [])
    if run.error:
        outcome = "error"
    elif removed:
        outcome = "answered_with_removals"
    else:
        outcome = "answered"
    return {
        "outcome": outcome,
        "model": run.model,
        "prompt_version": PROMPT_VERSION,
        "rules_version": RULES_VERSION,
        "kb_version": differential.kb_version if differential else None,
        "input_sha256": run.input_sha256,
        "safety_level": assessment.level or "NONE",
        "possibility_ids": [p.id for p in differential.possibilities] if differential else [],
        "raw_answer": run.raw,
        "checked_answer": run.answer,
        "removed": list(removed),
        "error": run.error[:300] if run.error else None,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "duration_ms": run.duration_ms,
    }


def save_record(record: dict[str, Any], token: str) -> dict[str, Any]:
    """Save with the health worker's own login (the database checks it).
    Returns {"saved": bool, "note": str} for the screen. Never raises."""
    try:
        sb.request("POST", TABLE_PATH, token=token, json_body=record,
                   prefer="return=minimal")
    except sb.SupabaseError as exc:
        return {"saved": False,
                "note": f"The AI record could not be saved ({exc.message}). "
                        "The check above is still valid."}
    except Exception:  # noqa: BLE001 - a record problem must never stop a check
        return {"saved": False,
                "note": "The AI record could not be saved. The check above is still valid."}
    return {"saved": True, "note": "AI request recorded."}


def record_ai_request(run: AiRun, assessment: Assessment,
                      differential: Optional[Differential], token: str) -> dict[str, Any]:
    return save_record(build_record(run, assessment, differential), token)
