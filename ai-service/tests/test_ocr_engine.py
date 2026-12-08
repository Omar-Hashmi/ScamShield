import unittest

from ocr_helpers import HAS_TESSERACT, REAL_ENGINE, needs_tesseract
import ocr_samples as samples
from app.ocr.engine import TesseractEngine, parse_tsv, valid_lang_code
from app.ocr.errors import OcrEngineError

TSV = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
       "1\t1\t0\t0\t0\t0\t0\t0\t100\t50\t-1\t\n"
       "5\t1\t1\t1\t1\t1\t10\t10\t40\t12\t96.5\tHello\n"
       "5\t1\t1\t1\t1\t2\t60\t10\t40\t12\t88\t\"quoted\"\ttab\n"
       "5\t1\t1\t1\t2\t1\t10\t30\t40\t12\t-1\tgarbage\n"
       "5\t1\t1\t1\t2\t2\t10\t30\t40\t12\t91\t   \n"
       "5\t1\t2\t1\t1\t1\t10\t60\t40\t12\tabc\tbad-row\n"
       "5\t1\t2\t1\t1\t2\t10\t60\t40\t12\t75\tOK\n")


class ParseTsv(unittest.TestCase):
    def test_parses_only_valid_word_rows(self):
        ws = parse_tsv(TSV)
        self.assertEqual([w.text for w in ws], ["Hello", "\"quoted\"\ttab", "OK"])
        self.assertAlmostEqual(ws[0].conf, 0.965)
        self.assertEqual((ws[2].block, ws[2].line), (2, 1))

    def test_empty(self):
        self.assertEqual(parse_tsv(""), [])


class Languages(unittest.TestCase):
    def test_validation(self):
        for good in ("eng", "urd", "chi_sim", "eng2"):
            self.assertTrue(valid_lang_code(good))
        for bad in ("", "e", "eng;rm -rf", "../etc", "eng urd", "a" * 40, "eng+urd"):
            self.assertFalse(valid_lang_code(bad), bad)


class RealEngine(unittest.TestCase):
    def test_missing_binary_is_reported_not_raised(self):
        e = TesseractEngine("definitely-not-a-real-binary-xyz")
        self.assertFalse(e.available())
        self.assertEqual(e.languages(), frozenset())
        self.assertEqual(e.version(), "unavailable")

    def test_invalid_language_never_reaches_the_shell(self):
        with self.assertRaises(OcrEngineError) as cm:
            REAL_ENGINE.recognize(samples.blank(100, 100), "eng;touch /tmp/pwned", 6, 5)
        self.assertEqual(cm.exception.code, "invalid_language")

    @needs_tesseract
    def test_reads_simple_text(self):
        ws = REAL_ENGINE.recognize(samples.chat(["Your account is blocked"]), "eng", 6, 20)
        self.assertIn("blocked", " ".join(w.text for w in ws).lower())
        self.assertTrue(all(0 <= w.conf <= 1 for w in ws))

    @needs_tesseract
    def test_blank_image_returns_no_words(self):
        self.assertEqual(REAL_ENGINE.recognize(samples.blank(), "eng", 6, 20), [])


if __name__ == "__main__":
    unittest.main()
