"""Ask Claude for possible causes, next steps and missing information."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..models.patient import Patient, to_prompt_text
from ..paths import PROMPTS_DIR
from ..safety.rules import Assessment

MODEL = "claude-opus-5-5"
DISCLAIMER = "This is a suggestion for the doctor. It is not a diagnosis."
PROMPT_PATH = PROMPTS_DIR / "system_prompt.md"


def load_system_prompt(path: Path = PROMPT_PATH) -> str:
    return path.read_text(encoding="utf-8")


def build_user_message(patient: Patient, assessment: Assessment) -> str:
    """The text sent to Claude. Contains no file number, name or ID."""
    return (
        to_prompt_text(patient)
        + "\n\n"
        + assessment.to_text()
        + "\n\nPlease give your suggestion in the required format."
    )


def _ensure_disclaimer(text: str) -> str:
    text = text.rstrip()
    if not text.endswith(DISCLAIMER):
        text += "\n\n" + DISCLAIMER
    return text


def get_suggestion(
    patient: Patient,
    assessment: Assessment,
    client: Optional[Any] = None,
) -> str:
    """Call Claude and return its suggestion as plain text.

    Raises anthropic SDK errors (auth, network, rate limit) to the caller.
    """
    import anthropic  # imported here so the rules and tests work without the SDK

    client = client or anthropic.Anthropic()

    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=load_system_prompt(),
        messages=[{"role": "user", "content": build_user_message(patient, assessment)}],
        output_config={"effort": "high"},
        # If the model declines a request, the API retries it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    if response.stop_reason == "refusal":
        return _ensure_disclaimer(
            "The AI could not answer for this patient. "
            "Please use the safety check above and clinical judgement."
        )

    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        text = "The AI gave an empty answer. Please try again."
    if response.stop_reason == "max_tokens":
        text += "\n\n(The answer was cut off. Please run it again.)"
    return _ensure_disclaimer(text)


def try_get_suggestion(
    patient: Patient,
    assessment: Assessment,
    client: Optional[Any] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Like get_suggestion, but never raises for API problems.

    Returns (suggestion_text, None) on success, or (None, error_message)
    with a short message a nurse can understand.
    """
    import anthropic

    try:
        return get_suggestion(patient, assessment, client), None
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
