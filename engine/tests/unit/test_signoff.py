"""The clinical sign-off list (Stage 2d) must list every limit the safety
layer uses, and docs/CLINICAL_SIGNOFF.md must match the code."""
import unittest
from unittest.mock import patch

from ironclad_engine.ai import checks as ai_checks
from ironclad_engine.differential import engine as differential
from ironclad_engine.patient_view import guide as patient_guide
from ironclad_engine.safety import combinations, news2, rules, signoff
from ironclad_engine.trends import changes

MODULES = {
    "safety.rules": rules,
    "safety.news2": news2,
    "safety.combinations": combinations,
    "trends.changes": changes,
    "differential.engine": differential,
    "ai.checks": ai_checks,
    "patient_view.guide": patient_guide,
}


def limits_in(module):
    """Every limit in a module: numbers, NEWS2 bands/points, plausible ranges."""
    for name, value in vars(module).items():
        if not name.isupper() or name.startswith("_"):
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            yield name
        elif name.endswith(("_BANDS", "_ABOVE", "_POINTS")):
            yield name


class EverythingIsListed(unittest.TestCase):
    def test_every_limit_in_the_code_is_on_the_list(self):
        refs = {ref for item in signoff.all_items() for ref in item.refs}
        missing = [f"{mod}.{name}" for mod, module in MODULES.items()
                   for name in limits_in(module) if f"{mod}.{name}" not in refs]
        self.assertEqual(missing, [], "Add these limits to safety/signoff.py")

    def test_every_plausible_range_is_listed(self):
        refs = {ref for item in signoff.all_items() for ref in item.refs}
        for key in rules.PLAUSIBLE:
            self.assertIn(f"safety.rules.PLAUSIBLE[{key}]", refs)

    def test_every_sign_word_list_is_listed(self):
        rules_listed = [i.rule for i in signoff.all_items() if i.id.startswith("H")]
        self.assertEqual(len(rules_listed), len(rules.SIGN_PATTERNS))

    def test_refs_point_to_real_constants(self):
        for item in signoff.all_items():
            for ref in item.refs:
                mod, _, name = ref.rpartition(".")
                if mod in MODULES and "[" not in ref:
                    self.assertTrue(hasattr(MODULES[mod], name), ref)


class ListIsWellFormed(unittest.TestCase):
    def test_ids_are_unique(self):
        ids = [i.id for i in signoff.all_items()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_item_says_how_well_founded_it_is(self):
        for i in signoff.all_items():
            self.assertIn(i.basis, {signoff.PUBLISHED, signoff.DRAFT, signoff.NOT_RECORDED})
            if i.basis == signoff.PUBLISHED:
                self.assertNotIn("Not recorded", i.source)

    def test_values_come_from_the_code(self):
        with patch.object(rules, "LOW_OXYGEN", 90):
            a3 = next(i for i in signoff.all_items() if i.id == "A3")
        self.assertIn("under 90%", a3.value)

    def test_json_for_the_web_page(self):
        d = signoff.to_dict()
        self.assertEqual(d["rules_version"], rules.RULES_VERSION)
        self.assertTrue(all(s["items"] for s in d["sections"]))


class DocumentIsUpToDate(unittest.TestCase):
    def test_docs_file_matches_the_code(self):
        on_disk = signoff.DOC_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(on_disk, signoff.to_markdown(),
                         "Run: python -m ironclad_engine.safety.signoff --write")


if __name__ == "__main__":
    unittest.main()
