"""Record a clinician's review of a condition (Stage 3d).

The doctor reviews on paper (the printable review pack at
/clinic/knowledge/review). Afterwards the founder records the result here:

    python -m ironclad_engine.knowledge.review --list
    python -m ironclad_engine.knowledge.review malaria \\
        --by "Dr A. Example" --registration "MP 0000000" --on 2026-12-10

Steps a condition can take:  draft -> clinician-reviewed -> approved.
Any CHANGES the doctor asked for must be made in the condition file
first; this tool only records that the (changed) file was reviewed.

Safety: the file is changed only if the whole knowledge base still
passes the automatic checker afterwards; otherwise it is put back.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from ironclad_engine.knowledge.base import (
    Condition, KnowledgeError, load_knowledge_base,
)
from ironclad_engine.paths import KNOWLEDGE_DIR

# Which status may follow which.
NEXT_STEP = {
    "clinician-reviewed": {"draft", "clinician-reviewed"},
    "approved": {"clinician-reviewed", "approved"},
}
REVIEW_EVERY_DAYS = 365

STATUS_LINE = re.compile(r"^status:[ \t]*(\S+)[ \t]*$", re.MULTILINE)
REVIEW_BLOCK = re.compile(r"^review:.*\n(?:(?:[ \t]+.*|[ \t]*)\n)*", re.MULTILINE)


class ReviewError(Exception):
    """The review could not be recorded. The message says why."""


def _q(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)  # a JSON string is valid YAML


def record_review(condition_id: str, *, reviewed_by: str, registration: str,
                  reviewed_on: date, status: str = "clinician-reviewed",
                  next_review: Optional[date] = None, today: Optional[date] = None,
                  root: Path = KNOWLEDGE_DIR) -> Condition:
    """Mark a condition as reviewed. Returns the condition as now loaded."""
    today = today or date.today()
    reviewed_by, registration = reviewed_by.strip(), registration.strip()
    problems = []
    if status not in NEXT_STEP:
        problems.append(f"status must be one of: {', '.join(NEXT_STEP)}.")
    if not reviewed_by:
        problems.append("the reviewer's name is missing.")
    if not registration:
        problems.append("the reviewer's registration number (HPCSA / SANC) is missing.")
    if reviewed_on > today:
        problems.append("the review date cannot be in the future.")
    next_review = next_review or reviewed_on + timedelta(days=REVIEW_EVERY_DAYS)
    if next_review <= reviewed_on:
        problems.append("the next review date must be after the review date.")

    path = root / "conditions" / f"{condition_id}.yaml"
    if not path.is_file():
        problems.append(f"there is no condition called '{condition_id}'.")
    if problems:
        raise ReviewError("Review not recorded: " + " ".join(problems))

    original = path.read_text(encoding="utf-8")
    found = STATUS_LINE.findall(original)
    if len(found) != 1:
        raise ReviewError(f"Review not recorded: {path.name} must have exactly one "
                          "top-level 'status:' line.")
    current = found[0]
    if current not in NEXT_STEP[status]:
        why = ("it must be clinician-reviewed first" if status == "approved"
               else "it is already approved")
        raise ReviewError(f"Review not recorded: '{condition_id}' is '{current}'; {why}.")

    text = STATUS_LINE.sub(f"status: {status}", original, count=1)
    text = REVIEW_BLOCK.sub("", text).rstrip("\n") + "\n"
    text += ("\nreview:\n"
             f"  reviewed_by: {_q(reviewed_by)}\n"
             f"  registration: {_q(registration)}\n"
             f"  reviewed_on: {reviewed_on.isoformat()}\n"
             f"  next_review: {next_review.isoformat()}\n")

    path.write_text(text, encoding="utf-8")
    try:
        kb = load_knowledge_base(root)
    except KnowledgeError as exc:
        path.write_text(original, encoding="utf-8")  # put it back
        raise ReviewError(f"Review not recorded (file left unchanged): {exc}") from exc
    return kb.condition(condition_id)


def status_table(root: Path = KNOWLEDGE_DIR) -> str:
    kb = load_knowledge_base(root)
    lines = [f"Knowledge base {kb.version}"]
    for c in kb.conditions:
        who = f"  ({c.review['reviewed_by']}, {c.review['reviewed_on']})" if c.review else ""
        lines.append(f"  {c.id:<28} {c.status}{who}")
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Record a clinician's review of a condition.")
    ap.add_argument("condition", nargs="?", help="condition id, e.g. malaria")
    ap.add_argument("--list", action="store_true", help="show every condition's status")
    ap.add_argument("--by", help="reviewer's full name")
    ap.add_argument("--registration", help="HPCSA or SANC registration number")
    ap.add_argument("--on", type=date.fromisoformat, help="review date, YYYY-MM-DD")
    ap.add_argument("--next", type=date.fromisoformat, help="next review date (default: 1 year)")
    ap.add_argument("--status", default="clinician-reviewed", choices=sorted(NEXT_STEP))
    args = ap.parse_args(argv)

    if args.list or not args.condition:
        print(status_table())
        return 0
    if not (args.by and args.registration and args.on):
        ap.error("--by, --registration and --on are all needed.")
    try:
        c = record_review(args.condition, reviewed_by=args.by, registration=args.registration,
                          reviewed_on=args.on, status=args.status, next_review=args.next)
    except ReviewError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Recorded: {c.name} is now '{c.status}' (next review {c.review['next_review']}).")
    print("Now raise the version in knowledge/kb.yaml and run the tests.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
