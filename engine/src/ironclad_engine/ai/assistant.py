"""Stage 5 - the AI helper (Claude), for health workers only.

The AI gets the patient, the safety check and the software's list of
possible illnesses. It answers in fixed boxes (checks.ANSWER_SCHEMA),
and every answer passes the automatic checks (checks.py) before anyone
sees it. The AI can explain and suggest; it can never change the safety
level or the software's list.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from ..differential.engine import Differential
from ..models.patient import Patient, to_prompt_text
from ..paths import PROMPTS_DIR
from ..safety.rules import Assessment
from .checks import ANSWER_SCHEMA, check_answer

MODEL = "claude-opus-5-5"
EFFORT = "high"
PROMPT_VERSION = "2026.12-p3"   # raise when prompts/system_prompt.md changes
DISCLAIMER = "This is a suggestion for the health worker. It is not a diagnosis."
PROMPT_PATH = PROMPTS_DIR / "system_prompt.md"


NO_KEY = "AI not available: no API key is set on the server."


def api_key_set() -> bool:
    """True if the server has an Anthropic key (or login token) set."""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def preload_sdk() -> None:
    """Load the Anthropic library in advance (it takes several seconds the
    first time), so the first health worker does not wait for it."""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        pass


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


def _danger_ids(differential: Optional[Differential]) -> list[str]:
    if differential is None:
        return []
    return [p.id for p in differential.possibilities if p.danger_signs]


@dataclass
class AiRun:
    """Everything about one AI request, for the screen AND the audit record.
    Holds no patient text: input_sha256 is a fingerprint of what was sent."""
    input_sha256: str
    answer: Optional[dict[str, Any]] = None   # checked answer (shown on screen)
    error: Optional[str] = None               # message for the nurse
    raw: Optional[dict[str, Any]] = None      # what the AI wrote, before the checks
    model: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    duration_ms: int = 0


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_answer(patient: Patient, assessment: Assessment,
               differential: Optional[Differential] = None,
               client: Optional[Any] = None) -> dict[str, Any]:
    """Call Claude and return the CHECKED answer as a dict.

    Raises AiProblem for an unusable answer, and anthropic SDK errors
    (auth, network, rate limit) to the caller.
    """
    message = build_user_message(patient, assessment, differential)
    run = AiRun(input_sha256=fingerprint(message))
    return _ask(run, message, differential, client)


def _ask(run: AiRun, message: str, differential: Optional[Differential],
         client: Optional[Any]) -> dict[str, Any]:
    """The request itself. Fills in `run` as it goes (raw, usage, model)."""
    import anthropic  # imported here so the rules and tests work without the SDK

    client = client or anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=load_system_prompt(),
        messages=[{"role": "user", "content": message}],
        output_config={"effort": EFFORT,
                       "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
        # If the model declines a request, the API retries it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    run.model = getattr(response, "model", MODEL)
    usage = getattr(response, "usage", None)
    run.input_tokens = getattr(usage, "input_tokens", None)
    run.output_tokens = getattr(usage, "output_tokens", None)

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
    run.raw = raw

    checked = check_answer(raw, _listed(differential), _danger_ids(differential))
    return {**checked.to_dict(), "disclaimer": DISCLAIMER,
            "model": run.model, "prompt_version": PROMPT_VERSION}


def answer_as_text(answer: dict[str, Any]) -> str:
    """A checked answer as plain text (for the command line)."""
    lines = [answer["summary"]] if answer.get("summary") else []
    for w in answer.get("extra_warnings", []):
        lines.append(f"EXTRA WARNING: {w}")
    for r in answer.get("reminders", []):
        lines.append(f"REMINDER: {r}")
    if answer.get("top_three"):
        lines.append("Top 3 most likely (AI suggestion):")
        lines += [f"  {i}. {x['name']}: {x['reason']}"
                  for i, x in enumerate(answer["top_three"], start=1)]
    if answer.get("all_possibilities"):
        lines.append("All possibilities to consider:")
        lines += [f"  - {x['name']}" + ("" if x.get("library_id") else " (not in the Ironclad library)")
                  + f": {x['reason']}" for x in answer["all_possibilities"]]
    for title, key in (("Questions to ask", "questions_to_ask"),
                       ("Missing information", "missing_information")):
        if answer.get(key):
            lines.append(f"{title}:")
            lines += [f"  - {x}" for x in answer[key]]
    for r in answer.get("checks", {}).get("removed", []):
        lines.append(f"[Check] {r}")
    lines.append(answer.get("disclaimer", DISCLAIMER))
    return "\n".join(lines)


def run_ai(patient: Patient, assessment: Assessment,
           differential: Optional[Differential] = None,
           client: Optional[Any] = None) -> AiRun:
    """Ask the AI. Never raises for API problems: the result is in run.answer
    or run.error (a short message a nurse can understand)."""
    message = build_user_message(patient, assessment, differential)
    run = AiRun(input_sha256=fingerprint(message))
    if client is None and not api_key_set():
        # No key: answer at once, without loading the (slow) Anthropic library.
        run.error = NO_KEY
        return run
    import anthropic

    started = time.monotonic()
    try:
        run.answer = _ask(run, message, differential, client)
    except AiProblem as exc:
        run.error = str(exc)
    except TypeError as exc:
        # The SDK raises TypeError when no API key or login is set at all.
        if "authentication" not in str(exc).lower():
            raise
        run.error = NO_KEY
    except anthropic.AuthenticationError:
        run.error = "AI not available: the server's API key is wrong."
    except anthropic.APIConnectionError:
        run.error = "AI not available: the server has no internet connection."
    except anthropic.RateLimitError:
        run.error = "AI is busy. Please try again in a minute."
    except anthropic.APIStatusError as exc:
        run.error = f"AI error ({exc.status_code}). Please try again later."
    run.duration_ms = int((time.monotonic() - started) * 1000)
    return run


def try_get_answer(patient: Patient, assessment: Assessment,
                   differential: Optional[Differential] = None,
                   client: Optional[Any] = None) -> tuple[Optional[dict], Optional[str]]:
    """Like run_ai, returning just (answer, None) or (None, error_message)."""
    run = run_ai(patient, assessment, differential, client)
    return run.answer, run.error
