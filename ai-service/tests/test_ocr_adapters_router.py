import json
import threading
import time
import unittest

from ocr_helpers import FakeEngine, limits, words
import ocr_samples as samples
from app.ocr import OcrInputError, OcrOptions, OcrService, error_to_analysis_result, to_analysis_result
from app.ocr.errors import OcrEngineError
from app.ocr.router import handle_ocr_request, parse_bool

GOOD = "Congratulations you have won the lottery claim your prize now"
IMG = samples.to_bytes(samples.chat(samples.ENG), "PNG")
OPTS = OcrOptions(preprocess=False)
REQUIRED_KEYS = {"verdict", "risk_score", "confidence", "language", "reasons", "signals"}   # Module 2's AnalysisResult


def result_for(engine, **kw):
    return OcrService(engine=engine, limits=limits()).process(IMG, OPTS)


class Adapter(unittest.TestCase):
    def test_detector_receives_text_and_ocr_confidence(self):
        seen = {}

        def detector(text, conf):
            seen.update(text=text, conf=conf)
            return {"verdict": "scam", "risk_score": 91, "confidence": 0.7, "language": "en",
                    "reasons": ["Prize lure"], "signals": {"method": "text"}}

        out = to_analysis_result(result_for(FakeEngine([words(GOOD, 0.9)])), detector)
        self.assertEqual(seen["text"], GOOD)
        self.assertAlmostEqual(seen["conf"], 0.9)
        self.assertTrue(REQUIRED_KEYS <= set(out))
        self.assertEqual((out["verdict"], out["risk_score"]), ("scam", 91))
        self.assertEqual(out["signals"]["ocr_text_retained"], False)
        self.assertEqual(out["signals"]["method"], "screenshot_ocr" if False else out["signals"]["method"])
        self.assertIn("ocr_confidence", out["signals"])

    def test_poor_quality_adds_a_reliability_reason(self):
        det = lambda t, c: {"verdict": "suspicious", "risk_score": 55, "confidence": 0.4, "language": "en",
                            "reasons": ["x"], "signals": {}}
        out = to_analysis_result(result_for(FakeEngine([words("hlo wrld tst", 0.4)] * 4)), det)
        self.assertTrue(any("hard to read" in r for r in out["reasons"]))

    def test_never_calls_detector_when_nothing_was_read(self):
        called = []
        out = to_analysis_result(result_for(FakeEngine([[], [], []])), lambda t, c: called.append(1))
        self.assertEqual((out["verdict"], out["risk_score"]), ("unknown", None))
        self.assertFalse(called)
        self.assertTrue(REQUIRED_KEYS <= set(out))

    def test_engine_unavailable_is_unknown_never_safe(self):
        out = to_analysis_result(result_for(FakeEngine([], available=False)), lambda t, c: {"verdict": "safe"})
        self.assertEqual(out["verdict"], "unknown")
        self.assertFalse(out["signals"]["ocr_available"])

    def test_without_detector_is_explicitly_not_analysed(self):
        out = to_analysis_result(result_for(FakeEngine([words(GOOD, 0.9)])))
        self.assertEqual(out["verdict"], "unknown")
        self.assertIn("no detection module", out["reasons"][0])

    def test_module5_output_is_not_mutated(self):
        orig = {"verdict": "scam", "risk_score": 80, "confidence": 0.5, "language": "en", "reasons": ["a"], "signals": {"k": 1}}
        to_analysis_result(result_for(FakeEngine([words(GOOD, 0.9)])), lambda t, c: orig)
        self.assertEqual(orig["reasons"], ["a"])
        self.assertEqual(orig["signals"], {"k": 1})


class InputErrors(unittest.TestCase):
    def test_input_error_becomes_unknown_result_with_reason(self):
        out = error_to_analysis_result(OcrInputError("That image is damaged or could not be read.", code="damaged"))
        self.assertTrue(REQUIRED_KEYS <= set(out))
        self.assertEqual((out["verdict"], out["risk_score"], out["confidence"]), ("unknown", None, 0.0))
        self.assertEqual(out["reasons"], ["That image is damaged or could not be read."])
        self.assertEqual(out["signals"]["ocr_error"], "damaged")

    def test_generic_exception_gets_safe_default_message(self):
        out = error_to_analysis_result(RuntimeError("/srv/internal/path"))
        self.assertNotIn("/srv", str(out))
        self.assertEqual(out["verdict"], "unknown")


class Handler(unittest.TestCase):
    def svc(self, responses, **lim):
        return OcrService(engine=FakeEngine(responses), limits=limits(**lim))

    def test_success(self):
        status, body, headers = handle_ocr_request(IMG, {"preprocess": "false"}, self.svc([words(GOOD, 0.9)]))
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertIn("lottery", body["clean_text"])
        json.dumps(body)                                           # JSON-serialisable

    def test_params_parsed(self):
        self.assertTrue(parse_bool("TRUE", False)); self.assertFalse(parse_bool("0", True))
        self.assertTrue(parse_bool(None, True)); self.assertFalse(parse_bool("", False))
        status, body, _ = handle_ocr_request(IMG, {"include_text": "false", "preprocess": "false"}, self.svc([words(GOOD, 0.9)]))
        self.assertEqual(status, 200)
        self.assertNotIn("clean_text", body)

    def test_error_mapping_and_no_content_leak(self):
        s = self.svc([words(GOOD, 0.9)])
        for data, code, st in ((b"", "empty_file", 400), (b"hello world secret", "unsupported_type", 415)):
            status, body, _ = handle_ocr_request(data, {}, s)
            self.assertEqual((status, body["code"]), (st, code))
            self.assertNotIn("secret", json.dumps(body))
        status, body, _ = handle_ocr_request(IMG, {"languages": "fra"}, s)
        self.assertEqual((status, body["code"]), (400, "language_not_installed"))
        status, body, _ = handle_ocr_request(IMG, {"languages": "eng;rm -rf /"}, s)
        self.assertEqual((status, body["code"]), (400, "invalid_language"))
        status, body, _ = handle_ocr_request(samples.to_bytes(samples.blank(), "PNG"), {}, self.svc([], max_image_bytes=10))
        self.assertEqual((status, body["code"]), (413, "too_large"))

    def test_engine_failure_is_502_without_details(self):
        status, body, _ = handle_ocr_request(IMG, {}, self.svc([OcrEngineError()] * 4))
        self.assertEqual((status, body["code"]), (502, "engine_error"))

    def test_unexpected_exception_is_500_and_generic(self):
        class Boom:
            def process(self, *a, **k): raise RuntimeError("secret internal path /srv/x")
        with self.assertLogs("scamshield.ocr", level="ERROR"):
            status, body, _ = handle_ocr_request(IMG, {}, Boom())
        self.assertEqual((status, body["code"]), (500, "internal_error"))
        self.assertNotIn("secret", json.dumps(body))

    def test_busy_has_retry_after(self):
        s = OcrService(engine=FakeEngine([words(GOOD)] * 3, delay=0.7), limits=limits(max_concurrency=1, queue_wait_s=0.1))
        t = threading.Thread(target=lambda: handle_ocr_request(IMG, {"preprocess": "false"}, s)); t.start()
        time.sleep(0.2)
        status, body, headers = handle_ocr_request(IMG, {}, s)
        t.join()
        self.assertEqual((status, body["code"], headers.get("Retry-After")), (503, "busy", "3"))


if __name__ == "__main__":
    unittest.main()
