import io
import unittest

import numpy as np
from PIL import Image

from ocr_helpers import limits
import ocr_samples as samples
from app.ocr import imaging
from app.ocr.errors import OcrInputError


def png(im): return samples.to_bytes(im, "PNG")


class SniffAndLoad(unittest.TestCase):
    def test_sniff_formats(self):
        im = samples.blank(100, 100)
        self.assertEqual(imaging.sniff_format(samples.to_bytes(im, "PNG")), "png")
        self.assertEqual(imaging.sniff_format(samples.to_bytes(im, "JPEG")), "jpeg")
        self.assertEqual(imaging.sniff_format(samples.to_bytes(im, "WEBP")), "webp")
        self.assertIsNone(imaging.sniff_format(samples.to_bytes(im, "GIF")))
        self.assertIsNone(imaging.sniff_format(b"%PDF-1.4 ..."))
        self.assertIsNone(imaging.sniff_format(b""))

    def test_loads_all_supported_formats(self):
        im = samples.blank(300, 200)
        for fmt in ("PNG", "JPEG", "WEBP"):
            img, st = imaging.load_image(samples.to_bytes(im, fmt), limits())
            self.assertEqual(img.mode, "RGB")
            self.assertEqual((st.width, st.height), (300, 200))

    def assertRejected(self, data, code, status, lim=None):
        with self.assertRaises(OcrInputError) as cm:
            imaging.load_image(data, lim or limits())
        self.assertEqual(cm.exception.code, code)
        self.assertEqual(cm.exception.http_status, status)

    def test_rejections(self):
        self.assertRejected(b"", "empty_file", 400)
        self.assertRejected(b"not an image at all", "unsupported_type", 415)
        self.assertRejected(samples.to_bytes(samples.blank(100, 100), "GIF"), "unsupported_type", 415)
        self.assertRejected(png(samples.blank(500, 500)), "too_large", 413, limits(max_image_bytes=100))
        self.assertRejected(png(samples.blank(10, 400)), "too_small", 422)

    def test_decompression_bomb_rejected_before_decoding(self):
        bomb = Image.new("1", (20000, 20000), 1)          # 400 MP, but only a few KB as PNG
        data = samples.to_bytes(bomb, "PNG")
        self.assertLess(len(data), 200_000)
        self.assertRejected(data, "too_many_pixels", 413)

    def test_corrupt_and_truncated(self):
        good = png(samples.chat(samples.ENG))
        self.assertRejected(good[:len(good) // 2], "damaged", 422)
        self.assertRejected(good[:40] + b"\x00" * 200, "damaged", 422)

    def test_transparency_composited_on_white(self):
        rgba = Image.new("RGBA", (200, 200), (0, 0, 0, 0))             # fully transparent
        img, st = imaging.load_image(png(rgba), limits())
        self.assertEqual(img.getpixel((10, 10)), (255, 255, 255))
        self.assertFalse(st.dark_background)

    def test_exif_orientation_applied_and_metadata_dropped(self):
        im = samples.blank(600, 300)
        exif = Image.Exif(); exif[0x0112] = 6                            # rotate 90 deg
        exif[0x010F] = "SecretCameraMaker"
        buf = io.BytesIO(); im.save(buf, "JPEG", exif=exif)
        img, st = imaging.load_image(buf.getvalue(), limits())
        self.assertEqual((img.width, img.height), (300, 600))
        self.assertFalse(img.getexif())                                 # re-rendered bitmap: no metadata

    def test_animated_webp_uses_first_frame(self):
        frames = [samples.blank(200, 200, (255, 0, 0)), samples.blank(200, 200, (0, 0, 255))]
        buf = io.BytesIO(); frames[0].save(buf, "WEBP", save_all=True, append_images=frames[1:], duration=50)
        img, _ = imaging.load_image(buf.getvalue(), limits())
        self.assertEqual(img.size, (200, 200))

    def test_dark_background_detection(self):
        _, light = imaging.load_image(png(samples.chat(samples.ENG)), limits())
        _, dark = imaging.load_image(png(samples.chat(samples.ENG, dark=True)), limits())
        self.assertFalse(light.dark_background)
        self.assertTrue(dark.dark_background)


class Enhancement(unittest.TestCase):
    def test_scale_plan(self):
        lim = limits()
        self.assertEqual(imaging.plan_scale(1080, 2400, lim), 1.0)
        self.assertAlmostEqual(imaging.plan_scale(500, 800, lim), 2.8, places=1)
        self.assertEqual(imaging.plan_scale(300, 300, lim), 3.0)             # capped at 3x
        self.assertAlmostEqual(imaging.plan_scale(8000, 4000, lim), 0.5, places=2)

    def test_variants(self):
        img, st = imaging.load_image(png(samples.chat(samples.ENG, dark=True)), limits())
        cache = {}
        enh = imaging.build_variant("enhanced", img, st, 1.0, cache)
        self.assertEqual(enh.mode, "L")
        self.assertGreater(enh.getpixel((5, 5)), 150)                        # dark page was inverted to light
        binary = imaging.build_variant("binary", img, st, 1.0, cache)
        self.assertTrue(set(np.unique(np.asarray(binary)).tolist()) <= {0, 255})
        self.assertIs(imaging.build_variant("enhanced", img, st, 1.0, cache), enh)   # cached
        self.assertIsNone(imaging.build_variant("nonsense", img, st, 1.0, cache))

    def test_binary_skipped_for_huge_images(self):
        big = Image.new("L", (4000, 3500), 255)
        self.assertIsNone(imaging.binarized(big))


if __name__ == "__main__":
    unittest.main()
