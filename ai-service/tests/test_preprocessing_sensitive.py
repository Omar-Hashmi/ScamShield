import unittest

from app.preprocessing import preprocess_text
from detectors import analyze_text


class SensitivePreprocessingScenarios(unittest.TestCase):
    def test_english_category_mentions_are_reported_without_values(self):
        result = preprocess_text(
            "Your bank account is blocked. Send your OTP and ATM PIN to verify. "
            "We also need your CVV, password, CNIC, IBAN and debit card details."
        )
        self.assertEqual(
            set(result["entities"]["sensitive_categories"]),
            {"otp", "atm_pin", "cvv", "password", "cnic", "bank_account", "payment_card"},
        )
        self.assertEqual(sum(result["entities"]["sensitive_values"].values()), 0)
        self.assertNotIn("__otp__", result["clean_text"])

    def test_actual_sensitive_values_are_masked_even_when_redaction_is_disabled(self):
        secrets = ["481927", "1234", "987", "hunter2", "35202-1234567-1", "4111111111111111", "1234567890123456"]
        text = (
            "OTP: 481927; ATM PIN: 1234; CVV: 987; password: hunter2; "
            "CNIC: 35202-1234567-1; card: 4111111111111111; bank account number: 1234567890123456"
        )
        result = preprocess_text(text, redact_sensitive=False)
        for secret in secrets:
            with self.subTest(secret_type=len(secret)):
                self.assertNotIn(secret, repr(result))
        counts = result["entities"]["sensitive_values"]
        self.assertGreaterEqual(counts["otp"], 1)
        self.assertGreaterEqual(counts["pin"], 1)
        self.assertGreaterEqual(counts["cvv"], 1)
        self.assertGreaterEqual(counts["password"], 1)
        self.assertGreaterEqual(counts["cnic"], 1)
        self.assertGreaterEqual(counts["card"], 1)
        self.assertGreaterEqual(counts["bank_account"], 1)
        self.assertTrue(result["sensitive"]["redacted"])

    def test_roman_urdu_categories_and_values(self):
        result = preprocess_text("Apna OTP 481927 aur ATM PIN 1234, CNIC aur bank account number 123456789012 bhejein.")
        categories = set(result["entities"]["sensitive_categories"])
        self.assertTrue({"otp", "atm_pin", "cnic", "bank_account"}.issubset(categories))
        self.assertNotIn("481927", result["clean_text"])
        self.assertNotIn("1234", result["clean_text"])
        self.assertNotIn("123456789012", result["clean_text"])

    def test_urdu_script_categories_and_values(self):
        result = preprocess_text("اپنا او ٹی پی ۴۸۱۹۲۷ اور اے ٹی ایم پن ۱۲۳۴، شناختی کارڈ اور بینک اکاؤنٹ نمبر ۱۲۳۴۵۶۷۸۹۰۱۲ بھیجیں۔")
        categories = set(result["entities"]["sensitive_categories"])
        self.assertTrue({"otp", "atm_pin", "cnic", "bank_account"}.issubset(categories))
        for secret in ("481927", "1234", "123456789012"):
            self.assertNotIn(secret, result["clean_text"])

    def test_code_mixed_categories_are_reported(self):
        result = preprocess_text("Apna OTP 481927 send karein, password: secret9 aur debit card details share karein.")
        self.assertTrue({"otp", "password", "payment_card"}.issubset(set(result["entities"]["sensitive_categories"])))
        self.assertNotIn("481927", result["clean_text"])
        self.assertNotIn("secret9", result["clean_text"])

    def test_category_mentions_do_not_change_educational_warning_verdict(self):
        warning = "Scam warning: do not share your OTP or ATM PIN with anyone."
        prepared = preprocess_text(warning)
        analysis = analyze_text(warning)
        self.assertIn("otp", prepared["entities"]["sensitive_categories"])
        self.assertIn("atm_pin", prepared["entities"]["sensitive_categories"])
        self.assertEqual(analysis["verdict"], "safe")
        self.assertFalse(analysis["signals"]["features"]["sensitive_data_request"])


if __name__ == "__main__":
    unittest.main()
