import logging
import os
import tempfile
import unittest

from ocr_helpers import FakeEngine, limits, needs_tesseract, words
import ocr_samples as samples
from app.ocr import OcrOptions, OcrService

SECRET = "TOPSECRETWORD4711"
IMG = samples.to_bytes(samples.chat([f"Your code is {SECRET} please keep it private for everyone"]), "PNG")


def listing():
    return {(d, f) for d, _, fs in os.walk(tempfile.gettempdir()) for f in fs}


class Privacy(unittest.TestCase):
    def test_no_files_written_and_content_never_logged(self):
        before_tmp, before_cwd = listing(), set(os.listdir("."))
        svc = OcrService(engine=FakeEngine([words(f"your code is {SECRET} keep it private", 0.95)]), limits=limits())
        with self.assertLogs("scamshield.ocr", level="INFO") as logs:
            r = svc.process(IMG, OcrOptions(preprocess=False))
        self.assertIn(SECRET, r.clean_text)
        self.assertNotIn(SECRET, "\n".join(logs.output))                   # only counts/timings are logged
        self.assertEqual(listing() - before_tmp, set())                    # nothing left in the temp folder
        self.assertEqual(set(os.listdir(".")), before_cwd)

    @needs_tesseract
    def test_real_engine_uses_stdin_not_files(self):
        before = listing()
        OcrService(limits=limits()).process(IMG, OcrOptions(preprocess=False))
        self.assertEqual(listing() - before, set())

    def test_metadata_summary_never_contains_text(self):
        svc = OcrService(engine=FakeEngine([words(f"hello {SECRET} there friend", 0.95)]), limits=limits())
        d = svc.process(IMG, OcrOptions(preprocess=False)).to_dict(include_text=False)
        self.assertNotIn(SECRET, str(d))

    def test_attempt_records_carry_no_text(self):
        svc = OcrService(engine=FakeEngine([words(f"hello {SECRET} there friend", 0.95)]), limits=limits())
        d = svc.process(IMG, OcrOptions(preprocess=False)).to_dict(include_text=True)
        self.assertNotIn(SECRET, str(d["attempts"]))
        self.assertNotIn(SECRET, str(d["image"]))


if __name__ == "__main__":
    unittest.main()
