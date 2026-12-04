"""Stage 5 - the AI helper (Claude), for health workers only.

The AI gets the patient, the safety check and the software's list of
possible illnesses. It answers in fixed boxes (checks.ANSWER_SCHEMA),
and every answer passes the automatic checks (checks.py) before anyone
sees it. The AI can explain and suggest; it can never change the safety
level or the software's list.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from ..differential.engine import Differential
from ..models.patient import Patient, to_prompt_text
from ..paths import PROMPTS_DIR
from ..safety.rules import Assessment
from .checks import ANSWER_SCHEMA, check_answer

MODEL = "claude-opus-5-5"
EFFORT = "high"
PROMPT_VERSION = "2026.12-p2"   # raise when prompts/system_prompt.md changes
DISCLAIMER = "This is a suggestion for the health worker. It is not a diagnosis."
PROMPT_PATH = PROMPTS_DIR / "system_prompt.md"


class AiProblem(Exception):
    """The AI gave no usable answer. The message is safe to show a nurse."""


def load_system_prompt(path: Path = PROMPT_PATH) -> str:
    return path.read_text(encoding="utf-8")


def build_user_message(patient: Patient, assessment: Assessment,
                       differential: Optional[Differential] = None) -> str:
    """The text sent to Claude. Contains no file number, name or ID."""
    parts = [to_prompt_text(patient), assessment.to_text()]
    if differential is not None:
        parts.append(differential.to_text())
    parts.append("Please answer in the required format.")
    return "\n\n".join(parts)


def _listed(differential: Optional[Differential]) -> dict[str, str]:
    if differential is None:
        return {}
    return {p.id: p.name for p in differential.possibilities}


def get_answer(patient: Patient, assessment: Assessment,
               differential: Optional[Differential] = None,
               client: Optional[Any] = None) -> dict[str, Any]:
    """Call Claude and return the CHECKED answer as a dict.

    Raises AiProblem for an unusable answer, and anthropic SDK errors
    (auth, network, rate limit) to the caller.
    """
    import anthropic  # imported here so the rules and tests work without the SDK

    client = client or anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=load_system_prompt(),
        messages=[{"role": "user",
                   "content": build_user_message(patient, assessment, differential)}],
        output_config={"effort": EFFORT,
                       "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
        # If the model declines a request, the API retries it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    if response.stop_reason == "refusal":
        raise AiProblem("The AI could not answer for this patient. "
                        "Please use the safety check and the list above.")
    if response.stop_reason == "max_tokens":
        raise AiProblem("The AI answer was cut off. Please try again.")
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        raw = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        raise AiProblem("The AI answer could not be read. Please try again.") from None
    if not isinstance(raw, dict):
        raise AiProblem("The AI answer could not be read. Please try again.")

    checked = check_answer(raw, _listed(differential))
    return {**checked.to_dict(), "disclaimer": DISCLAIMER,
            "model": getattr(response, "model", MODEL), "prompt_version": PROMPT_VERSION}


def answer_as_text(answer: dict[str, Any]) -> str:
    """A checked answer as plain text (for the command line)."""
    lines = [answer["summary"]] if answer.get("summary") else []
    for w in answer.get("extra_warnings", []):
        lines.append(f"EXTRA WARNING: {w}")
    if answer.get("about_listed"):
        lines.append("About the possible illnesses:")
        lines += [f"  - {x['name']}: {x['comment']}" for x in answer["about_listed"]]
    if answer.get("other_possibilities"):
        lines.append("Other possibilities to consider (not from the Ironclad library):")
        lines += [f"  - {x['name']}: {x['reason']}" for x in answer["other_possibilities"]]
    for title, key in (("Questions to ask", "questions_to_ask"),
                       ("Missing information", "missing_information")):
        if answer.get(key):
            lines.append(f"{title}:")
            lines += [f"  - {x}" for x in answer[key]]
    for r in answer.get("checks", {}).get("removed", []):
        lines.append(f"[Check] {r}")
    lines.append(answer.get("disclaimer", DISCLAIMER))
    return "\n".join(lines)


def try_get_answer(patient: Patient, assessment: Assessment,
                   differential: Optional[Differential] = None,
                   client: Optional[Any] = None) -> tuple[Optional[dict], Optional[str]]:
    """Like get_answer, but never raises for API problems.

    Returns (answer, None) on success, or (None, error_message) with a
    short message a nurse can understand.
    """
    import anthropic

    try:
        return get_answer(patient, assessment, differential, client), None
    except AiProblem as exc:
        return None, str(exc)
    except TypeError as exc:
        # The SDK raises TypeError when no API key or login is set at all.
        if "authentication" not in str(exc).lower():
            raise
        return None, "AI not available: no API key is set on the server."
    except anthropic.AuthenticationError:
        return None, "AI not available: the server's API key is wrong."
    except anthropic.APIConnectionError:
        return None, "AI not available: the server has no internet connection."
    except anthropic.RateLimitError:
        return None, "AI is busy. Please try again in a minute."
    except anthropic.APIStatusError as exc:
        return None, f"AI error ({exc.status_code}). Please try again later."
