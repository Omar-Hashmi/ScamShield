import json
import tempfile
import unittest
from pathlib import Path

from detectors import analyze_text
from module_5 import RuleConfigurationError, analyze_rules, load_rules


class ModuleFiveTests(unittest.TestCase):
    def test_keyword_phrase_categories_and_case_insensitivity(self):
        out = analyze_rules("Pay a PROCESSING fee now to claim your prize")
        ids = {hit["rule_id"] for hit in out["rule_hits"]}
        self.assertIn("financial-upfront-fee", ids)
        self.assertIn("prize-lure", ids)
        self.assertIn("financial", out["categories"])
        self.assertTrue(all(hit["evidence"] for hit in out["rule_hits"]))

    def test_urdu_unicode_and_mixed_text(self):
        out = analyze_rules("آپ کا account بند ہوگا، اپنا او ٹی پی بھیجیں")
        ids = {hit["rule_id"] for hit in out["rule_hits"]}
        self.assertIn("account-threat", ids)
        self.assertIn("credential-otp-request", ids)

    def test_no_partial_word_match_or_common_word_only(self):
        self.assertEqual(analyze_rules("banking account payment")["rule_hits"], [])

    def test_empty_missing_and_invalid_types(self):
        self.assertEqual(analyze_rules(None)["rule_hits"], [])
        self.assertEqual(analyze_rules("")["rule_hits"], [])
        with self.assertRaises(TypeError):
            analyze_rules(123)
        self.assertEqual(analyze_text(None, model_allowed=False)["verdict"], "unknown")

    def test_long_text_is_bounded(self):
        out = analyze_rules(("safe words " * 3000) + "pay a processing fee")
        self.assertTrue(out["truncated"])
        self.assertEqual(out["rule_hits"], [])

    def test_invalid_and_duplicate_configuration_are_rejected(self):
        configs = ([{"id": "same-id", "category": "x", "severity": "low", "pattern": "("}],
                   [{"id": "same-id", "category": "x", "severity": "low", "pattern": "x"},
                    {"id": "same-id", "category": "x", "severity": "low", "pattern": "y"}])
        for config in configs:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "rules.json"
                path.write_text(json.dumps(config), encoding="utf-8")
                with self.assertRaises(RuleConfigurationError):
                    load_rules(path)

    def test_integrated_analysis_preserves_explainable_rule_evidence(self):
        out = analyze_text("You won a prize! Pay a processing fee to receive it.", model_allowed=False)
        module5 = out["signals"]["module_5"]
        self.assertIn("financial-upfront-fee", {hit["rule_id"] for hit in module5["rule_hits"]})
        self.assertIn("prize", module5["categories"])
        self.assertEqual(module5["rules_version"], "1")


if __name__ == "__main__":
    unittest.main()
