import unittest

from detectors import analyze_phone, analyze_screenshot_text, analyze_text, analyze_url


class DetectorScenarios(unittest.TestCase):
    def test_sms_scam_and_legitimate_message(self):
        scam = analyze_text("Your bank account will be suspended today. Send your OTP now to claim the refund. http://bit.ly/claim")
        legit = analyze_text("Hi Sam, your appointment is confirmed for Tuesday at 3 pm. Reply if you need to reschedule.")
        self.assertIn(scam["verdict"], {"suspicious", "scam"})
        self.assertEqual(legit["verdict"], "safe")
        self.assertGreater(scam["risk_score"], legit["risk_score"])
        self.assertTrue(scam["reasons"])

    def test_protective_message_is_not_misread_as_a_scam(self):
        result = analyze_text("Scam warning: do not share your OTP with anyone and do not click unexpected bank links.")
        self.assertEqual(result["verdict"], "safe")

    def test_any_direct_sensitive_information_request_is_high_risk(self):
        examples = [
            "Please send your date of birth and home address to verify your account.",
            "Reply with your email address and mobile number to unlock the refund.",
            "Enter your bank account number and card details to receive the transfer.",
            "Tell me your passport number and national ID so I can confirm your identity.",
            "Send your OTP now to prevent the account from being closed.",
            "We sent you a message code so please tell us the code so we can transfer the money to your account.",
        ]
        for text in examples:
            with self.subTest(text=text):
                result = analyze_text(text)
                self.assertEqual(result["verdict"], "scam")
                self.assertGreaterEqual(result["risk_score"], 90)
                self.assertTrue(result["signals"]["features"]["sensitive_data_request"])

    def test_upfront_job_fee_is_high_risk_despite_sms_model(self):
        result = analyze_text("You're hired! Pay a registration fee now to secure your remote job.")
        self.assertEqual(result["verdict"], "scam")
        self.assertGreaterEqual(result["risk_score"], 85)
        self.assertTrue(result["signals"]["features"]["employment_fee_request"])

    def test_payment_and_pressure_signals_are_not_scored_safe(self):
        examples = [
            "Your parcel is on hold. Pay the delivery fee today to receive it.",
            "Final warning: your account will be suspended today. Verify it immediately at example.test.",
        ]
        for text in examples:
            with self.subTest(text=text):
                result = analyze_text(text)
                self.assertNotEqual(result["verdict"], "safe")

    def test_urdu_and_roman_urdu_scam_indicators(self):
        urdu = analyze_text("آپ کا بینک اکاؤنٹ آج ہی بند ہو جائے گا، اپنا او ٹی پی بھیجیں تاکہ آپ کا انعام مل سکے۔")
        roman = analyze_text("Aapka account band ho jayega, foran OTP bhejein aur fee jama karein.")
        warning = analyze_text("فراڈ سے بچیں، اپنا او ٹی پی کسی کے ساتھ شیئر نہ کریں۔")
        self.assertNotEqual(urdu["verdict"], "safe")
        self.assertNotEqual(roman["verdict"], "safe")
        self.assertEqual(warning["verdict"], "safe")

    def test_email_sender_mismatch_is_explained(self):
        result = analyze_text("From: Billing <billing@known.example>\nReply-To: help@random.example\nSubject: Verify your account\nPay the fee now.")
        legitimate = analyze_text("From: Alex <alex@work.example>\nSubject: Meeting notes\nHere are the notes from our project meeting. No action is needed.")
        self.assertNotEqual(result["verdict"], "safe")
        self.assertEqual(legitimate["verdict"], "safe")
        self.assertTrue(any("Reply-To" in reason for reason in result["reasons"]))
        self.assertFalse(result["signals"]["model_applicable"])

    def test_url_scoring_distinguishes_normal_and_impersonation_links(self):
        legitimate = analyze_url("https://www.microsoft.com/")
        suspicious = analyze_url("https://paypal.com@secure-paypal-login.top/verify")
        self.assertEqual(legitimate["verdict"], "safe")
        self.assertIn(suspicious["verdict"], {"suspicious", "scam"})
        self.assertGreater(suspicious["risk_score"], legitimate["risk_score"])
        self.assertFalse(suspicious["signals"]["live_reputation_checked"])

    def test_phone_requires_call_context_and_uses_it(self):
        no_context = analyze_phone("+923001234567", "")
        scam_context = analyze_phone("+923001234567", "Caller claimed to be my bank and threatened to close my account unless I read out my OTP immediately.", {"country": "PK", "kind": "number"})
        legit_context = analyze_phone("+14155552671", "Caller confirmed my appointment time and did not ask for payment or private information.", {"country": "US", "kind": "number"})
        self.assertEqual(no_context["verdict"], "unknown")
        self.assertIsNone(no_context["risk_score"])
        self.assertGreater(scam_context["risk_score"], legit_context["risk_score"])

    def test_screenshot_assessment_uses_ocr_text_and_its_quality(self):
        result = analyze_screenshot_text("Your account will be suspended today. Send your OTP immediately.", 0.9)
        legitimate = analyze_screenshot_text("Your appointment is confirmed for Tuesday at 3 pm. Reply if you need to reschedule.", 0.94)
        self.assertNotEqual(result["verdict"], "safe")
        self.assertEqual(legitimate["verdict"], "safe")
        self.assertLessEqual(result["confidence"], 0.58)
        unclear = analyze_screenshot_text("", 0.0)
        self.assertEqual(unclear["verdict"], "unknown")
        self.assertIsNone(unclear["risk_score"])

    def test_screenshot_job_pitch_and_whatsapp_code_are_scored_from_context(self):
        job_offer = (
            "Good morning. My name is Alicia Freeman from Landy Resource Group. You have been shortlisted "
            "for a job briefing with our company. The role pays $75/hour and allows you to work from home "
            "and choose your own hours. Are you interested?"
        )
        whatsapp_code = (
            "Your WhatsApp code: 591-059. You can also tap on this link to verify your phone: "
            "v.whatsapp.com/591059. Don't share this code with others."
        )
        job = analyze_screenshot_text(job_offer, 0.95)
        code = analyze_screenshot_text(whatsapp_code, 0.95)

        self.assertEqual(job["verdict"], "suspicious")
        self.assertTrue(job["signals"]["features"]["high_pay_remote_job"])
        self.assertGreater(job["risk_score"], code["risk_score"])
        # A code notice that explicitly says not to share the code is not itself a scam request.
        self.assertEqual(code["verdict"], "safe")
        self.assertFalse(code["signals"]["features"]["sensitive_data_request"])

    def test_whatsapp_code_followed_by_a_request_to_share_is_high_risk(self):
        text = "Your WhatsApp code is 591059. Please send me the code so I can verify your account."
        result = analyze_screenshot_text(text, 0.95)
        self.assertEqual(result["verdict"], "scam")
        self.assertIn("otp", result["signals"]["detected_categories"])

    def test_short_or_ambiguous_text_is_inconclusive(self):
        result = analyze_text("Hi")
        self.assertEqual(result["verdict"], "unknown")
        self.assertIsNone(result["risk_score"])

    def test_sensitive_disclosure_categories_are_contextual_and_high_risk(self):
        examples = {
            "Please send your OTP to restore access.": "otp",
            "Read out your ATM PIN so I can verify the card.": "atm_pin",
            "Reply with the CVV on your debit card.": "cvv",
            "Enter your password to receive the refund.": "password",
            "Send your bank account details and IBAN for the transfer.": "bank_details",
            "Upload your CNIC and credit card number to claim the prize.": "cnic",
            "Tell us your financial information and wallet details.": "financial_information",
            "What is your CVV?": "cvv",
            "Could you give me your IBAN to process the payment?": "iban",
        }
        for text, category in examples.items():
            with self.subTest(category=category):
                result = analyze_text(text)
                self.assertEqual(result["verdict"], "scam")
                self.assertGreaterEqual(result["risk_score"], 90)
                self.assertIn(category, result["signals"]["detected_categories"])

    def test_sensitive_values_are_never_returned_in_analysis(self):
        secret = "481927"
        result = analyze_text(f"Send me your OTP {secret} now to unlock your bank account.")
        serialized = str(result)
        self.assertNotIn(secret, serialized)
        self.assertIn("otp", result["signals"]["detected_categories"])

    def test_sensitive_information_keywords_without_a_request_are_not_scam_signals(self):
        examples = [
            "I changed my password yesterday and forgot the old one.",
            "The bank details are printed on the public company website.",
            "My debit card has a CVV on the back; what does CVV mean?",
            "The ATM PIN is private and should stay secret.",
            "I emailed the report yesterday. My password was reset today.",
        ]
        for text in examples:
            with self.subTest(text=text):
                result = analyze_text(text)
                self.assertFalse(result["signals"]["features"]["sensitive_data_request"])
                self.assertEqual(result["signals"]["detected_categories"], [])

    def test_roman_urdu_sensitive_requests_and_warning(self):
        scam = analyze_text("Apna ATM PIN mujhe batao aur OTP bhejein warna account band ho jayega.")
        warning = analyze_text("Fraud se bachne ke liye apna OTP kisi ke saath share na karein.")
        self.assertEqual(scam["verdict"], "scam")
        self.assertIn("atm_pin", scam["signals"]["detected_categories"])
        self.assertIn("otp", scam["signals"]["detected_categories"])
        self.assertEqual(warning["verdict"], "safe")
        self.assertFalse(warning["signals"]["features"]["sensitive_data_request"])

    def test_urdu_script_sensitive_requests_and_education_are_distinguished(self):
        scam = analyze_text("اپنا او ٹی پی اور شناختی کارڈ نمبر ہمیں بھیجیں تاکہ اکاؤنٹ بحال ہو جائے۔")
        warning = analyze_text("فراڈ سے بچیں، اپنا او ٹی پی کسی کو نہ دیں اور پاس ورڈ شیئر نہ کریں۔")
        self.assertEqual(scam["verdict"], "scam")
        self.assertIn("otp", scam["signals"]["detected_categories"])
        self.assertIn("cnic", scam["signals"]["detected_categories"])
        self.assertEqual(warning["verdict"], "safe")
        self.assertFalse(warning["signals"]["features"]["sensitive_data_request"])

    def test_harmless_code_mixed_message_does_not_flag_keywords(self):
        result = analyze_text("Mera bank account hai, password yaad nahi aa raha. Can you explain password reset?")
        self.assertFalse(result["signals"]["features"]["sensitive_data_request"])
        self.assertEqual(result["signals"]["detected_categories"], [])


if __name__ == "__main__":
    unittest.main()
