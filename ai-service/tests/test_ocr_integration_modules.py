"""Cross-module checks. They run only when the other modules sit next to Module 4
(Module 3: app/preprocessing, Module 5: detectors.py) and are skipped otherwise."""
import unittest

from ocr_helpers import limits, needs_tesseract
import ocr_samples as samples
from app.ocr import OcrOptions, OcrService, to_analysis_result

try:
    from app.preprocessing import preprocess_text
    HAS_M3 = True
except Exception:
    HAS_M3 = False
try:
    from detectors import analyze_screenshot_text
    HAS_M5 = True
except Exception:
    HAS_M5 = False

ENG = samples.ENG


@needs_tesseract
@unittest.skipUnless(HAS_M3, "Module 3 (app.preprocessing) not present")
class WithModule3(unittest.TestCase):
    def test_ocr_text_flows_into_module3(self):
        svc = OcrService(limits=limits())
        r = svc.process(samples.to_bytes(samples.chat(ENG), "PNG"), OcrOptions(preprocess=True, redact_sensitive=True))
        m3 = r.preprocessing
        self.assertIsNotNone(m3)
        self.assertEqual(m3["source"], "ocr")
        self.assertEqual(m3["language"]["code"], "en")
        self.assertEqual([u["domain"] for u in m3["entities"]["urls"]], ["bit.ly"])
        self.assertIn("pkr 5000000", m3["clean_text"])
        self.assertEqual(m3["entities"]["phones"][0]["normalized"], "+923001234567")

    def test_roman_urdu_screenshot_identified(self):
        r = OcrService(limits=limits()).process(samples.to_bytes(samples.chat(samples.ROMAN), "PNG"), OcrOptions())
        self.assertEqual(r.preprocessing["language"]["code"], "roman_ur")

    def test_sensitive_values_masked_when_requested(self):
        im = samples.chat(["Send your OTP 482913 now and CNIC 35202-1234567-1 to claim the prize"])
        r = OcrService(limits=limits()).process(samples.to_bytes(im, "PNG"), OcrOptions(redact_sensitive=True))
        self.assertNotIn("482913", r.preprocessing["clean_text"])
        self.assertNotIn("1234567-1", r.preprocessing["clean_text"])


@needs_tesseract
@unittest.skipUnless(HAS_M5, "Module 5 (detectors.analyze_screenshot_text) not present")
class WithModule5(unittest.TestCase):
    def test_scam_screenshot_scores_high_and_legit_scores_low(self):
        svc = OcrService(limits=limits())
        scam = svc.process(samples.to_bytes(samples.chat(ENG), "PNG"), OcrOptions(preprocess=False))
        out = to_analysis_result(scam, analyze_screenshot_text)
        self.assertEqual(set(out) >= {"verdict", "risk_score", "confidence", "reasons", "signals"}, True)
        self.assertGreaterEqual(out["risk_score"], 60, out)
        self.assertEqual(out["signals"]["ocr_text_retained"], False)

        legit = svc.process(samples.to_bytes(samples.chat(
            ["Hi Ali, the meeting is at 5 pm tomorrow in the main office. Please bring the printed report."]), "PNG"),
            OcrOptions(preprocess=False))
        out2 = to_analysis_result(legit, analyze_screenshot_text)
        self.assertLess(out2["risk_score"] if out2["risk_score"] is not None else 0, 40, out2)

    def test_ocr_confidence_caps_overall_confidence(self):
        scam = OcrService(limits=limits()).process(samples.to_bytes(samples.chat(ENG), "PNG"), OcrOptions(preprocess=False))
        out = to_analysis_result(scam, analyze_screenshot_text)
        self.assertLessEqual(out["confidence"], 0.58)               # Module 5's own cap for screenshots


if __name__ == "__main__":
    unittest.main()
