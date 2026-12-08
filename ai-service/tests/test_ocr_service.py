import threading
import time
import unittest

from ocr_helpers import FakeEngine, HAS_TESSERACT, W, limits, needs_tesseract, words
import ocr_samples as samples
from app.ocr import OcrBusyError, OcrEngineError, OcrInputError, OcrOptions, OcrService, OcrTimeoutError
from app.ocr.errors import OcrTimeoutError as _T  # noqa: F401

PNG = lambda im: samples.to_bytes(im, "PNG")
GOOD = "Congratulations you have won the lottery claim your prize now"
OPTS = OcrOptions(preprocess=False)


def svc(engine, **lim):
    return OcrService(engine=engine, limits=limits(**lim))


class PlanLogic(unittest.TestCase):
    img = PNG(samples.chat(samples.ENG))

    def test_good_first_attempt_stops_immediately(self):
        e = FakeEngine([words(GOOD, 0.95)])
        r = svc(e).process(self.img, OPTS)
        self.assertEqual(len(e.calls), 1)
        self.assertEqual((r.status, r.attempts[0].variant, r.languages_used), ("ok", "enhanced", "eng"))

    def test_poor_first_attempt_tries_more_and_keeps_best(self):
        e = FakeEngine([words("claim prze now", 0.40), words(GOOD, 0.90)])
        r = svc(e).process(self.img, OPTS)
        self.assertEqual(len(e.calls), 2)
        self.assertEqual(e.calls[1]["psm"], 11)                       # second try: sparse-text mode
        self.assertIn("lottery", r.clean_text)
        self.assertEqual(r.attempts[1].words, len(GOOD.split()))

    def test_attempt_budget_respected(self):
        e = FakeEngine([words("x y z", 0.3)] * 10)
        r = svc(e, max_attempts=3).process(self.img, OPTS)
        self.assertEqual(len(e.calls), 3)
        self.assertEqual([a.variant for a in r.attempts], ["enhanced", "enhanced", "binary"])

    def test_urdu_pass_chosen_when_it_reads_better(self):
        garbage = words("a1 b2 ~~ c3", 0.30)
        urdu = [W("آپ", .9), W("کا", .9), W("اکاؤنٹ", .88), W("بند", .9), W("ہے", .9)]
        e = FakeEngine([garbage, urdu], langs=("eng", "urd"))
        r = svc(e).process(self.img, OPTS)
        self.assertEqual([c["languages"] for c in e.calls][:2], ["eng", "urd+eng"])
        self.assertEqual(r.languages_used, "urd+eng")
        self.assertEqual(r.script, "arabic")
        self.assertIn("اکاؤنٹ", r.clean_text)

    def test_urdu_not_tried_when_english_is_good(self):
        e = FakeEngine([words(GOOD, 0.95)], langs=("eng", "urd"))
        svc(e).process(self.img, OPTS)
        self.assertEqual([c["languages"] for c in e.calls], ["eng"])

    def test_missing_urdu_data_is_explained(self):
        e = FakeEngine([[W("آپ", .8), W("کا", .8), W("اکاؤنٹ", .8)]], langs=("eng",))
        r = svc(e).process(self.img, OPTS)
        self.assertTrue(any("urd" in w for w in r.warnings))
        self.assertTrue(any("Urdu" in i for i in r.quality["issues"]))

    def test_no_text(self):
        r = svc(FakeEngine([[], [], []])).process(self.img, OPTS)
        self.assertEqual((r.status, r.clean_text, r.words), ("no_text", "", 0))

    def test_low_quality_status(self):
        r = svc(FakeEngine([words("hlo wrld tst", 0.4)] * 4)).process(self.img, OPTS)
        self.assertEqual(r.status, "low_quality")

    def test_engine_error_on_one_attempt_is_survivable(self):
        e = FakeEngine([OcrEngineError(), words(GOOD, 0.9)])
        r = svc(e).process(self.img, OPTS)
        self.assertEqual(r.status, "ok")
        self.assertEqual(r.attempts[0].error, "engine_error")
        self.assertTrue(any("failed" in w for w in r.warnings))

    def test_all_attempts_failing_raises(self):
        with self.assertRaises(OcrEngineError):
            svc(FakeEngine([OcrEngineError()] * 4)).process(self.img, OPTS)

    def test_timeout_raises_and_budget_is_passed_down(self):
        e = FakeEngine([OcrTimeoutError()])
        with self.assertRaises(OcrTimeoutError):
            svc(e, time_budget_s=7).process(self.img, OPTS)
        self.assertLessEqual(e.calls[0]["timeout"], 7)

    def test_engine_unavailable_is_a_result_not_an_exception(self):
        r = svc(FakeEngine([], available=False)).process(self.img, OPTS)
        self.assertEqual(r.status, "engine_unavailable")
        self.assertTrue(r.warnings)

    def test_small_images_are_enlarged_before_ocr(self):
        e = FakeEngine([words(GOOD, 0.95)])
        small = PNG(samples.chat(samples.ENG, width=420, size=17))
        r = svc(e).process(small, OPTS)
        self.assertGreater(e.calls[0]["size"][0], 420 * 2)
        self.assertEqual(r.image["scale"], 3.0)
        self.assertTrue(any("small" in i for i in r.quality["issues"]))

    def test_include_text_false_returns_metrics_only(self):
        r = svc(FakeEngine([words(GOOD, 0.95)])).process(self.img, OPTS)
        d = r.to_dict(include_text=False)
        for key in ("text", "clean_text", "preprocessing"):
            self.assertNotIn(key, d)
        self.assertFalse(d["text_returned"])
        self.assertIn("text", r.to_dict())

    def test_for_detection_matches_module5_signature(self):
        r = svc(FakeEngine([words(GOOD, 0.95)])).process(self.img, OPTS)
        text, conf = r.for_detection()
        self.assertEqual(text, r.clean_text)
        self.assertAlmostEqual(conf, 0.95)


class LanguageSelection(unittest.TestCase):
    img = PNG(samples.chat(samples.ENG))

    def test_explicit_language_validated(self):
        s = svc(FakeEngine([words(GOOD)], langs=("eng", "urd")))
        self.assertEqual(s.resolve_languages("urd+eng"), (["urd+eng"], False))
        self.assertEqual(s.resolve_languages("auto"), (["eng", "urd+eng"], False))
        for bad, code in (("fra", "language_not_installed"), ("eng;ls", "invalid_language"), ("a+b+c+d", "invalid_language")):
            with self.assertRaises(OcrInputError) as cm:
                s.resolve_languages(bad)
            self.assertEqual(cm.exception.code, code)
            self.assertEqual(cm.exception.http_status, 400)

    def test_installed_languages_listed_in_error_but_nothing_user_supplied_echoed_raw(self):
        s = svc(FakeEngine([], langs=("eng",)))
        with self.assertRaises(OcrInputError) as cm:
            s.resolve_languages("urd")
        self.assertIn("urd", cm.exception.public_message)


class Concurrency(unittest.TestCase):
    def test_busy_when_all_slots_taken(self):
        img = PNG(samples.chat(samples.ENG))
        s = svc(FakeEngine([words(GOOD)] * 3, delay=0.8), max_concurrency=1, queue_wait_s=0.1)
        t = threading.Thread(target=lambda: s.process(img, OPTS)); t.start()
        time.sleep(0.2)
        with self.assertRaises(OcrBusyError) as cm:
            s.process(img, OPTS)
        self.assertEqual(cm.exception.http_status, 503)
        t.join()
        self.assertEqual(s.process(img, OPTS).status, "ok")      # slot released afterwards

    def test_slot_released_after_error(self):
        img = PNG(samples.chat(samples.ENG))
        s = svc(FakeEngine([OcrEngineError()] * 4 + [words(GOOD)]), max_concurrency=1, queue_wait_s=0.2)
        with self.assertRaises(OcrEngineError):
            s.process(img, OPTS)
        self.assertEqual(s.process(img, OPTS).status, "ok")


@needs_tesseract
class RealOcr(unittest.TestCase):
    """End-to-end with the actual Tesseract engine."""

    def run_real(self, im, **kw):
        s = OcrService(limits=limits(**kw))
        return s.process(samples.to_bytes(im, "PNG"), OPTS)

    def assertContains(self, text, *needles):
        low = text.lower()
        for n in needles:
            self.assertIn(n.lower(), low, f"{n!r} missing in {text!r}")

    def test_english_light(self):
        r = self.run_real(samples.chat(samples.ENG))
        self.assertEqual(r.status, "ok")
        self.assertGreater(r.confidence, 0.85)
        self.assertContains(r.clean_text, "Congratulations", "5,000,000", "lottery", "CNIC", "OTP", "http://bit.ly/claim-prize")
        self.assertNotIn("Type a message", r.clean_text)           # UI chrome removed
        self.assertGreaterEqual(r.cleaning["ui_lines_removed"], 1)

    def test_dark_mode(self):
        r = self.run_real(samples.chat(samples.ENG, dark=True))
        self.assertTrue(r.image["dark_background"])
        self.assertGreater(r.confidence, 0.85)
        self.assertContains(r.clean_text, "lottery", "prize")

    def test_small_image_upscaled(self):
        r = self.run_real(samples.chat(samples.ENG, width=420, size=17))
        self.assertGreater(r.image["scale"], 2)
        self.assertContains(r.clean_text, "lottery", "claim")

    def test_roman_urdu_reads_as_latin(self):
        r = self.run_real(samples.chat(samples.ROMAN))
        self.assertContains(r.clean_text, "Aapka", "account", "bhejein", "band")
        self.assertEqual(r.script, "latin")

    def test_blank_image_is_no_text(self):
        r = self.run_real(samples.blank())
        self.assertEqual((r.status, r.clean_text), ("no_text", ""))

    def test_noise_does_not_become_text_for_detectors(self):
        r = self.run_real(samples.noise_image())
        self.assertIn(r.status, ("no_text", "low_quality"))
        self.assertLess(len(r.clean_text.split()), 8)          # junk words are filtered out
        self.assertLess(r.confidence, 0.5)

    def test_faded_screenshot_is_flagged_but_still_read(self):
        r = self.run_real(samples.low_contrast(samples.ENG))
        self.assertTrue(any("contrast" in i for i in r.quality["issues"]), r.quality)
        self.assertContains(r.clean_text, "lottery", "claim")   # autocontrast recovers the text

    def test_jpeg_and_webp_inputs(self):
        for fmt in ("JPEG", "WEBP"):
            r = OcrService(limits=limits()).process(samples.to_bytes(samples.chat(samples.ENG), fmt, quality=90), OPTS)
            self.assertContains(r.clean_text, "lottery")

    def test_timings_reported(self):
        r = self.run_real(samples.chat(samples.ENG))
        self.assertLess(r.timing_ms["total"], 20_000)
        self.assertEqual(r.engine["name"], "tesseract")


if __name__ == "__main__":
    unittest.main()
