"""Clinic assistant - command line.

Examples:
    python -m ironclad_engine.cli examples/urgent_bp_chest_pain.json
    python -m ironclad_engine.cli --interactive
    python -m ironclad_engine.cli examples/urgent_bp_chest_pain.json --no-ai
"""
from __future__ import annotations

import argparse
import sys

from ironclad_engine.intake import apply_catalogue, prepare_patient
from ironclad_engine.models.patient import Patient, load_patient, patient_from_dict
from ironclad_engine.safety.rules import assess

LINE = "=" * 64


def ask(question: str) -> str:
    return input(f"{question}: ").strip()


def ask_until_valid(question: str, field: str, build) -> None:
    """Keep asking until patient_from_dict accepts the answer."""
    while True:
        answer = ask(question)
        try:
            build(field, answer)
            return
        except ValueError as exc:
            print(f"  {exc}. Please try again (leave blank if not measured).")


def interactive_patient() -> Patient:
    print("Enter the patient details. Leave blank if not known or not measured.")
    print("Do NOT enter the patient's name or SA ID number.\n")
    data: dict = {"readings": {}}

    def top(key, value):
        trial = {**data, key: value}
        patient_from_dict(trial)
        data[key] = value

    def reading(key, value):
        trial = {**data, "readings": {**data["readings"], key: value}}
        patient_from_dict(trial)
        data["readings"][key] = value

    ask_until_valid("Clinic file number (stays on this computer)", "file_number", top)
    ask_until_valid("Age in years", "age", top)
    ask_until_valid("Sex (F/M)", "sex", top)
    if (data.get("sex") or "").upper().startswith("F"):
        ask_until_valid("Pregnant? (y/n)", "pregnant", top)
        if str(data.get("pregnant", "")).lower().startswith("y"):
            ask_until_valid("Weeks pregnant", "pregnancy_weeks", top)
    ask_until_valid("Blood pressure (e.g. 150/95)", "bp", reading)
    ask_until_valid("Pulse (beats/min)", "pulse", reading)
    ask_until_valid("Temperature (°C)", "temperature_c", reading)
    ask_until_valid("Blood sugar (mmol/L, or HI)", "blood_sugar_mmol", reading)
    ask_until_valid("Oxygen (%)", "oxygen_pct", reading)
    ask_until_valid("Weight (kg)", "weight_kg", reading)
    data["symptoms"] = ask("Symptoms (what the patient feels)")
    data["duration"] = ask("For how long")
    data["conditions"] = ask("Known conditions (comma separated)")
    data["medicines"] = ask("Current medicines (comma separated)")
    return prepare_patient(data)


def main(argv: list[str] | None = None) -> int:
    # Avoid crashes on Windows consoles that cannot print some characters.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    parser = argparse.ArgumentParser(description="Clinical support assistant")
    parser.add_argument("patient_file", nargs="?", help="Patient JSON file")
    parser.add_argument("-i", "--interactive", action="store_true",
                        help="Type the patient details in")
    parser.add_argument("--no-ai", action="store_true",
                        help="Only run the fixed-rule safety check (works offline)")
    args = parser.parse_args(argv)

    if args.interactive:
        patient = interactive_patient()
    elif args.patient_file:
        try:
            patient = apply_catalogue(load_patient(args.patient_file))
        except (OSError, ValueError) as exc:
            print(f"Could not read patient file: {exc}")
            return 2
    else:
        parser.print_help()
        return 2

    assessment = assess(patient)

    print(LINE)
    if patient.file_number:
        print(f"File number: {patient.file_number}")
    print(assessment.to_text())
    print(LINE)

    if args.no_ai:
        return 0

    from ironclad_engine.ai.assistant import answer_as_text, try_get_answer
    from ironclad_engine.differential import find_possibilities

    differential = find_possibilities(patient)
    print(differential.to_text())
    print(LINE)
    print("Asking the AI for suggestions...\n")
    answer, error = try_get_answer(patient, assessment, differential)
    if error:
        print(error)
        print("Set ANTHROPIC_API_KEY if needed (see README). "
              "The safety check above still applies.")
        return 1
    print(answer_as_text(answer))
    print(LINE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
