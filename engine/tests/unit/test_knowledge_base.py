"""Tests for the knowledge base checker (Stage 3a, knowledge/base.py).

The test entries are made up ("Test condition") and are NOT medical
content; they only prove that the checker catches each kind of mistake.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from ironclad_engine.knowledge.base import (
    KnowledgeError, default_knowledge_base, load_knowledge_base,
)
from ironclad_engine.paths import KNOWLEDGE_DIR

PERMITTED = {"status": "permitted", "checked_on": "2026-12-03",
             "checked_by": "Test founder", "terms": "Test terms."}


def source(sid="SRC-TEST-2020", licence=None, **kw):
    return {"id": sid, "title": "Test book", "publisher": "Test publisher", "year": 2020,
            "url": "https://example.org/test.pdf", "licence": licence or dict(PERMITTED), **kw}


def condition(cid="test-condition", **kw):
    data = {"id": cid, "name": "Test condition", "category": "infection",
            "must_not_miss": False, "status": "draft",
            "findings": [{"finding": "cough", "strength": "strong",
                          "source": "SRC-TEST-2020", "where": "Test chapter 1"}]}
    data.update(kw)
    return data


class KbFolder:
    """A throw-away knowledge folder with the real symptom list."""

    def __init__(self, sources=None, conditions=None, readings=None, version="test-1"):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "findings").mkdir()
        (self.root / "sources").mkdir()
        (self.root / "conditions").mkdir()
        shutil.copy(KNOWLEDGE_DIR / "findings" / "symptoms.yaml", self.root / "findings")
        self.write("kb.yaml", {"version": version})
        self.write("sources/sources.yaml", {"sources": sources if sources is not None else [source()]})
        self.write("findings/readings.yaml", {"readings": readings or []})
        for c in conditions or []:
            self.write(f"conditions/{c['id']}.yaml", c)

    def write(self, rel, data):
        (self.root / rel).write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def load(self):
        return load_knowledge_base(self.root)

    def errors(self):
        try:
            self.load()
        except KnowledgeError as exc:
            return str(exc)
        return ""

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


class Base(unittest.TestCase):
    def kb(self, **kw):
        folder = KbFolder(**kw)
        self.addCleanup(folder.cleanup)
        return folder

    def assertRefused(self, folder, *phrases):
        errors = folder.errors()
        self.assertTrue(errors, "expected the checker to refuse this")
        for p in phrases:
            self.assertIn(p, errors)


class RealKnowledgeBase(unittest.TestCase):
    def test_real_knowledge_base_passes_the_checker(self):
        kb = load_knowledge_base()
        self.assertTrue(kb.version)
        self.assertGreaterEqual(len(kb.sources), 2)

    def test_no_content_before_a_licence_is_checked(self):
        # Stage 3a: the register exists but nothing is permitted yet, so
        # there must be no conditions or reading findings.
        kb = default_knowledge_base()
        if not any(s.usable for s in kb.sources):
            self.assertEqual(kb.conditions, [])
            self.assertEqual(kb.readings, [])


class LicenceDecisionD27(unittest.TestCase):
    """The NDoH books may be used only while Ironclad is free and not for
    profit (D27). The condition must stay written in the register."""

    def test_ndoh_books_record_the_free_of_charge_condition(self):
        for s in default_knowledge_base().sources:
            if s.id.startswith("SRC-NDOH-") and s.usable:
                terms = s.licence["terms"]
                self.assertIn("free of", terms)
                self.assertIn("not for profit", terms)
                self.assertTrue(s.citation, s.id)


class FirstConditionsStage3c(unittest.TestCase):
    """The first fever/infection conditions (D28): drafts, from the PHC STG."""

    EXPECTED = {"pneumonia-adult", "pulmonary-tb-adult", "meningitis-acute",
                "urinary-tract-infection", "malaria", "typhoid-fever",
                "tick-bite-fever", "tonsillitis-pharyngitis"}

    def setUp(self):
        self.kb = default_knowledge_base()

    def facts(self, c):
        return [*c.findings, *c.risk_factors, *c.red_flags, *c.investigations]

    def test_first_conditions_are_present(self):
        self.assertTrue(self.EXPECTED <= {c.id for c in self.kb.conditions})

    def test_nothing_is_marked_reviewed_without_a_clinician(self):
        # No clinical advisor yet, so everything must still be a draft.
        for c in self.kb.conditions:
            self.assertEqual(c.status, "draft", c.id)
        for r in self.kb.readings:
            self.assertEqual(r["status"], "draft", r["id"])

    def test_every_fact_cites_the_phc_stg_with_a_page(self):
        for c in self.kb.conditions:
            for fact in self.facts(c):
                self.assertEqual(fact["source"], "SRC-NDOH-STG-PHC-2024", c.id)
                self.assertRegex(fact["where"], r"section \d+(\.\d+)*.*\(page \d+\.\d+\)", c.id)

    def test_guessed_strengths_are_labelled_for_review(self):
        for c in self.kb.conditions:
            self.assertIn("Ironclad draft judgement", " ".join(c.notes.split()), c.id)

    def test_danger_conditions_are_must_not_miss(self):
        for cid in ("pneumonia-adult", "pulmonary-tb-adult", "meningitis-acute", "malaria",
                    "typhoid-fever"):
            self.assertTrue(self.kb.condition(cid).must_not_miss, cid)


class GoodEntries(Base):
    def test_a_correct_condition_loads(self):
        kb = self.kb(conditions=[condition()]).load()
        self.assertEqual(kb.condition("test-condition").name, "Test condition")
        self.assertEqual(kb.to_dict()["counts"]["draft"], 1)

    def test_reading_finding_can_be_used_by_a_condition(self):
        reading = {"id": "test-reading", "name": "Test reading", "measurement": "pulse",
                   "operator": ">=", "value": 999, "source": "SRC-TEST-2020",
                   "where": "Test table", "status": "draft"}
        c = condition()
        c["findings"].append({"finding": "test-reading", "strength": "weak",
                              "source": "SRC-TEST-2020", "where": "Test page 2"})
        self.assertEqual(len(self.kb(conditions=[c], readings=[reading]).load().readings), 1)

    def test_reviewed_condition_with_full_review_loads(self):
        c = condition(status="clinician-reviewed", review={
            "reviewed_by": "Dr Test", "registration": "MP 0000000",
            "reviewed_on": "2027-01-15", "next_review": "2028-01-15"})
        self.kb(conditions=[c]).load()


class NoInventedFacts(Base):
    def test_unknown_source_refused(self):
        c = condition()
        c["findings"][0]["source"] = "SRC-MADE-UP-1999"
        self.assertRefused(self.kb(conditions=[c]), "not in the source register")

    def test_fact_without_where_refused(self):
        c = condition()
        del c["findings"][0]["where"]
        self.assertRefused(self.kb(conditions=[c]), "missing 'where'")

    def test_every_kind_of_fact_needs_a_source(self):
        c = condition(risk_factors=[{"factor": "test factor"}],
                      investigations=[{"test": "test test", "where": "x"}])
        self.assertRefused(self.kb(conditions=[c]),
                           "risk_factors 1: missing 'source'", "investigations 1: missing 'source'")

    def test_unknown_finding_refused(self):
        c = condition()
        c["findings"][0]["finding"] = "glowing-ears"
        self.assertRefused(self.kb(conditions=[c]), "not in the symptom list")


class LicenceFirst(Base):
    def test_unchecked_licence_cannot_be_used(self):
        folder = self.kb(sources=[source(licence={"status": "unchecked"})],
                         conditions=[condition()])
        self.assertRefused(folder, "licence is 'unchecked', not 'permitted'")

    def test_restricted_licence_cannot_be_used(self):
        lic = {**PERMITTED, "status": "restricted"}
        self.assertRefused(self.kb(sources=[source(licence=lic)], conditions=[condition()]),
                           "'restricted'")

    def test_checked_licence_must_say_who_when_and_terms(self):
        self.assertRefused(self.kb(sources=[source(licence={"status": "permitted"})]),
                           "checked_on", "checked_by", "terms")

    def test_bad_source_entries_refused(self):
        folder = self.kb(sources=[source(sid="my book"), source(url="http://x.org", year=20)])
        self.assertRefused(folder, "id must look like", "https://", "4-digit year")

    def test_duplicate_source_refused(self):
        self.assertRefused(self.kb(sources=[source(), source()]), "used twice")


class ReviewRules(Base):
    def test_draft_cannot_claim_a_review(self):
        c = condition(review={"reviewed_by": "Dr Test"})
        self.assertRefused(self.kb(conditions=[c]), "a draft cannot have a review")

    def test_approved_needs_reviewer_registration_and_dates(self):
        c = condition(status="approved")
        self.assertRefused(self.kb(conditions=[c]), "needs a 'review' section")
        c = condition(status="approved", review={"reviewed_by": "Dr Test",
                                                 "reviewed_on": "2027-01-15",
                                                 "next_review": "2026-01-15"})
        self.assertRefused(self.kb(conditions=[c]), "needs 'registration'",
                           "next_review must be after")


class FormatRules(Base):
    def test_id_must_match_file_name(self):
        folder = self.kb()
        folder.write("conditions/other-name.yaml", condition())
        self.assertRefused(folder, "must match the file name")

    def test_unknown_fields_and_bad_values_refused(self):
        c = condition(category="space", must_not_miss="maybe", icd10="15A", colour="red")
        c["findings"][0]["strength"] = "huge"
        self.assertRefused(self.kb(conditions=[c]), "unknown field 'colour'", "category",
                           "must_not_miss", "icd10", "strength")

    def test_age_group_must_be_known(self):
        self.assertRefused(self.kb(conditions=[condition(age_group="teens")]), "age_group")
        self.kb(conditions=[condition(age_group="adults")]).load()

    def test_needs_at_least_one_finding(self):
        self.assertRefused(self.kb(conditions=[condition(findings=[])]), "at least one finding")

    def test_duplicate_condition_names_refused(self):
        folder = self.kb(conditions=[condition("test-a"), condition("test-b")])
        self.assertRefused(folder, "used twice")

    def test_reading_id_cannot_clash_with_a_symptom(self):
        reading = {"id": "fever", "name": "x", "measurement": "temperature_c", "operator": ">=",
                   "value": 1, "source": "SRC-TEST-2020", "where": "x", "status": "draft"}
        self.assertRefused(self.kb(readings=[reading]), "id already used")

    def test_missing_version_and_bad_yaml_refused(self):
        folder = self.kb(version="")
        self.assertRefused(folder, "missing 'version'")
        (folder.root / "conditions" / "broken.yaml").write_text("id: [unclosed", encoding="utf-8")
        self.assertRefused(folder, "not valid YAML")

    def test_all_mistakes_reported_together(self):
        c1 = condition("test-a", status="nope")
        c2 = condition("test-b", name="Other", category="space")
        errors = self.kb(conditions=[c1, c2]).errors()
        self.assertIn("test-a", errors)
        self.assertIn("test-b", errors)


if __name__ == "__main__":
    unittest.main()
