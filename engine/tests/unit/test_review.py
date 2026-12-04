"""Tests for recording a clinician's review (Stage 3d, knowledge/review.py).
Uses throw-away test entries, never the real knowledge base files."""
import io
import unittest
from contextlib import redirect_stderr
from datetime import date

from ironclad_engine.knowledge.review import ReviewError, main, record_review, status_table
from tests.unit.test_knowledge_base import KbFolder, condition

TODAY = date(2026, 12, 4)
DOCTOR = dict(reviewed_by="Dr Test Reviewer", registration="MP 0000000")


class RecordReview(unittest.TestCase):
    def setUp(self):
        self.folder = KbFolder(conditions=[condition()])
        self.addCleanup(self.folder.cleanup)
        self.file = self.folder.root / "conditions" / "test-condition.yaml"

    def record(self, **kw):
        args = {**DOCTOR, "reviewed_on": date(2026, 12, 1), "today": TODAY,
                "root": self.folder.root, **kw}
        return record_review("test-condition", **args)

    def test_draft_becomes_clinician_reviewed(self):
        c = self.record()
        self.assertEqual(c.status, "clinician-reviewed")
        self.assertEqual(c.review["reviewed_by"], "Dr Test Reviewer")
        self.assertEqual(str(c.review["next_review"]), "2027-12-01")  # one year later
        self.assertEqual(self.folder.load().condition("test-condition").status,
                         "clinician-reviewed")

    def test_cannot_jump_from_draft_to_approved(self):
        before = self.file.read_text(encoding="utf-8")
        with self.assertRaisesRegex(ReviewError, "must be clinician-reviewed"):
            self.record(status="approved")
        self.assertEqual(self.file.read_text(encoding="utf-8"), before)

    def test_reviewed_then_approved_replaces_the_review(self):
        self.record()
        c = self.record(status="approved", reviewed_on=date(2026, 12, 3),
                        reviewed_by="Dr Second Reviewer")
        self.assertEqual(c.status, "approved")
        self.assertEqual(c.review["reviewed_by"], "Dr Second Reviewer")
        text = self.file.read_text(encoding="utf-8")
        self.assertEqual(len([ln for ln in text.splitlines() if ln.startswith("review:")]), 1)

    def test_approved_cannot_go_back_to_reviewed(self):
        self.record()
        self.record(status="approved")
        with self.assertRaisesRegex(ReviewError, "already approved"):
            self.record()

    def test_missing_details_and_future_date_refused(self):
        with self.assertRaises(ReviewError) as caught:
            self.record(reviewed_by=" ", registration="", reviewed_on=date(2027, 1, 1))
        msg = str(caught.exception)
        for phrase in ("name is missing", "registration number", "in the future"):
            self.assertIn(phrase, msg)

    def test_unknown_condition_refused(self):
        with self.assertRaisesRegex(ReviewError, "no condition called"):
            record_review("not-there", **DOCTOR, reviewed_on=date(2026, 12, 1), today=TODAY,
                          root=self.folder.root)

    def test_file_put_back_if_the_checker_fails(self):
        # Break another part of the knowledge base: the review must not be saved.
        self.folder.write("kb.yaml", {"version": ""})
        before = self.file.read_text(encoding="utf-8")
        with self.assertRaisesRegex(ReviewError, "file left unchanged"):
            self.record()
        self.assertEqual(self.file.read_text(encoding="utf-8"), before)

    def test_odd_characters_in_a_name_are_stored_safely(self):
        c = self.record(reviewed_by='Dr O\'Neil: "Test" #1')
        self.assertEqual(c.review["reviewed_by"], 'Dr O\'Neil: "Test" #1')

    def test_status_table_lists_conditions(self):
        self.assertIn("test-condition", status_table(self.folder.root))


class CommandLine(unittest.TestCase):
    def test_missing_reviewer_details_stop_the_command(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            main(["malaria", "--by", "Dr Test"])


if __name__ == "__main__":
    unittest.main()
