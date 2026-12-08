import unittest

from ocr_helpers import W
from app.ocr.cleaning import assemble_text, clean_ocr_text, repair_numbers, repair_urls, strip_ui


class Assemble(unittest.TestCase):
    def test_lines_and_paragraphs(self):
        ws = [W("Hello", block=1, par=1, line=1), W("world", block=1, par=1, line=1),
              W("second", block=1, par=1, line=2),
              W("Next", block=2, par=1, line=1), W("bubble", block=2, par=1, line=1)]
        text, n, lines = assemble_text(ws)
        self.assertEqual(text, "Hello world\nsecond\n\nNext bubble")
        self.assertEqual((n, lines), (5, 3))

    def test_reliable_read_keeps_shaky_words_and_drops_glyph_noise(self):
        good = [W(t, 0.95) for t in "Please do not share your".split()]
        ws = good + [W("|", 0.4), W("ab", 0.1), W("\u2014", 0.3), W("OTP", 0.15), W("Rs.", 0.2), W("5000", 0.3), W("!", 0.9)]
        text, _, _ = assemble_text(ws)
        self.assertEqual(text, "Please do not share your OTP Rs. 5000 !")      # shaky-but-real words survive

    def test_unreliable_read_keeps_only_well_read_words(self):
        junk = [W(t, 0.12) for t in "RES iad eee Poe aes ane".split()]
        ws = junk + [W("claim", 0.9), W("0300", 0.35), W("zzz", 0.4)]
        text, n, _ = assemble_text(ws)
        self.assertEqual(text, "claim 0300")
        self.assertEqual(n, 2)

    def test_empty(self):
        self.assertEqual(assemble_text([]), ("", 0, 0))


class Repairs(unittest.TestCase):
    def test_phone_digit_confusion(self):
        self.assertEqual(repair_numbers("call O3OO-1234567")[0], "call 0300-1234567")
        self.assertEqual(repair_numbers("call +92 3OO 1234567")[0], "call +92 300 1234567")
        self.assertEqual(repair_numbers("03OO1234567")[0], "03001234567")

    def test_amount_confusion(self):
        self.assertEqual(repair_numbers("Send Rs.5OOO now")[0], "Send Rs.5000 now")
        self.assertEqual(repair_numbers("PKR 1OO,OOO")[0], "PKR 100,000")

    def test_ordinary_words_and_numbers_untouched(self):
        for s in ["SOS BOB OLIVIA Illinois", "version 5.3 on iOS 17", "Session 3 at 03 pm", "ref 0123 OK", "Rs 5,000",
                  "do not share your OTP", "نہیں 5000 روپے"]:
            self.assertEqual(repair_numbers(s)[0], s, s)

    def test_url_repair(self):
        self.assertEqual(repair_urls("http:// bit .ly / Abc123")[0], "http://bit.ly/Abc123")
        self.assertEqual(repair_urls("www . hbl-secure . xyz/login")[0], "www.hbl-secure.xyz/login")
        self.assertEqual(repair_urls("HTTPS : // evil.pk/x")[0], "https://evil.pk/x")

    def test_sentence_text_not_mistaken_for_url(self):
        s = "Claim now. Online banking is closed. Click here.Com is a name. Visit the co. office"
        self.assertEqual(repair_urls(s)[0], s)


class UiChrome(unittest.TestCase):
    def test_strips_furniture_only(self):
        text = "10:42\n4G 87%\nYour account is blocked\nType a message\n10:41 PM\nToday\n✓✓\nCall 0300 1234567 at 10:42"
        out, n = strip_ui(text)
        self.assertEqual(out, "Your account is blocked\nCall 0300 1234567 at 10:42")
        self.assertEqual(n, 6)

    def test_message_content_that_looks_like_ui_is_kept_inside_sentences(self):
        out, n = strip_ui("Send a message to this number\nOnline shopping offer\nToday only 50% off")
        self.assertEqual(n, 0)


class FullClean(unittest.TestCase):
    def test_semantics_preserved(self):
        raw = "Do NOT share your OTP.\nنہیں! Rs. 5,000 ڈالر\nClick http:// bit .ly /x"
        out = clean_ocr_text(raw).text
        self.assertIn("NOT", out); self.assertIn("نہیں", out); self.assertIn("Rs. 5,000", out)
        self.assertIn("http://bit.ly/x", out)

    def test_idempotent(self):
        raw = "10:42\nCall O3OO 1234567 www . x . com/y\nType a message"
        once = clean_ocr_text(raw).text
        self.assertEqual(clean_ocr_text(once).text, once)

    def test_control_chars_and_length_cap(self):
        out = clean_ocr_text("a\x00b\u200bc " + "x" * 50, max_chars=10).text
        self.assertEqual(len(out), 10)
        self.assertNotIn("\x00", out)

    def test_ui_strip_can_be_disabled(self):
        self.assertIn("Type a message", clean_ocr_text("Type a message\nhello", strip_ui_chrome=False).text)


if __name__ == "__main__":
    unittest.main()
