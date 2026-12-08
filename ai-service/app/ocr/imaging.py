"""Safe image loading and OCR-oriented enhancement (Pillow + numpy only).

Security: the format is identified from the file's bytes (never the client's MIME type or file name),
the pixel count is checked from the header *before* decoding (decompression-bomb guard), and the image
is re-rendered into a fresh RGB bitmap so metadata (EXIF/GPS, ICC, text chunks) never travels further.
"""
from __future__ import annotations

import io
import warnings
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from .config import OcrLimits
from .errors import OcrInputError

_FORMATS = {"png": "PNG", "jpeg": "JPEG", "webp": "WEBP"}


def sniff_format(data: bytes) -> Optional[str]:
    """Return 'png' | 'jpeg' | 'webp' from magic bytes, else None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


@dataclass
class ImageStats:
    width: int
    height: int
    format: str
    megapixels: float
    median_luma: float
    contrast: float          # std-dev of luminance, 0..~100
    dark_background: bool


def load_image(data: bytes, limits: OcrLimits) -> Tuple[Image.Image, ImageStats]:
    """Validate + decode into a flat RGB image. Raises OcrInputError with a user-safe message."""
    if not data:
        raise OcrInputError("That file is empty.", code="empty_file", http_status=400)
    if len(data) > limits.max_image_bytes:
        mb = limits.max_image_bytes // (1024 * 1024)
        raise OcrInputError(f"That image is too large. The limit is {mb} MB.", code="too_large", http_status=413)
    fmt = sniff_format(data)
    if fmt is None:
        raise OcrInputError("Unsupported file. Upload a JPG, PNG or WebP screenshot.",
                            code="unsupported_type", http_status=415)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            if img.format != _FORMATS[fmt]:
                raise OcrInputError("The file content does not match its image type.", code="type_mismatch",
                                    http_status=415)
            w, h = img.size                       # header only - nothing decoded yet
            if w * h > limits.max_megapixels * 1_000_000:
                raise OcrInputError("That image has too many pixels to process safely.",
                                    code="too_many_pixels", http_status=413)
            if min(w, h) < limits.min_side_px:
                raise OcrInputError("That image is too small to contain readable text.",
                                    code="too_small", http_status=422)
            if getattr(img, "n_frames", 1) > 1:   # animated WebP/PNG: use the first frame
                img.seek(0)
            img.load()                            # decode now so damaged files fail here
    except OcrInputError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise OcrInputError("That image has too many pixels to process safely.", code="too_many_pixels",
                            http_status=413)
    except Exception:                             # truncated, corrupt, unsupported variant...
        raise OcrInputError("That image is damaged or could not be read.", code="damaged", http_status=422)

    try:
        img = ImageOps.exif_transpose(img)        # phone photos: honour the orientation flag
    except Exception:
        pass
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))   # transparent areas -> white, not black
        img = Image.alpha_composite(bg, rgba).convert("RGB")
    else:
        img = img.convert("RGB")
    img = Image.frombytes("RGB", img.size, img.tobytes())   # fresh bitmap: EXIF / GPS / ICC / text chunks are gone

    gray = np.asarray(img.convert("L").resize((min(512, img.width), min(512, img.height))), dtype=np.float32)
    median = float(np.median(gray))
    stats = ImageStats(width=img.width, height=img.height, format=fmt, megapixels=round(img.width * img.height / 1e6, 2),
                       median_luma=round(median, 1), contrast=round(float(gray.std()), 1),
                       dark_background=median < 110.0)
    return img, stats


# --------------------------------------------------------------------------- #
# Enhancement
# --------------------------------------------------------------------------- #
def plan_scale(width: int, height: int, limits: OcrLimits) -> float:
    """Tesseract reads best when text is ~25-35 px tall: enlarge small screenshots, shrink huge ones."""
    longest = max(width, height)
    if longest > limits.max_side_px:
        return limits.max_side_px / longest
    if width < 1000:
        scale = min(3.0, 1400.0 / width)
        if width * scale * height * scale > 25_000_000:
            scale = (25_000_000 / (width * height)) ** 0.5
        return max(1.0, scale)
    return 1.0


def _resize(img: Image.Image, scale: float) -> Image.Image:
    if abs(scale - 1.0) < 0.02:
        return img
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    return img.resize(size, Image.LANCZOS if scale < 1 else Image.BICUBIC)


def _pad(img: Image.Image, px: int = 24) -> Image.Image:
    arr = np.asarray(img)
    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]])
    return ImageOps.expand(img, border=px, fill=int(np.median(border)))


def enhanced(img_rgb: Image.Image, stats: ImageStats, scale: float) -> Image.Image:
    """Grayscale, dark-mode inversion, contrast stretch, mild sharpening, white-ish margin."""
    g = _resize(img_rgb.convert("L"), scale)
    if stats.dark_background:
        g = ImageOps.invert(g)                    # light text on dark bubbles -> dark text on light
    g = ImageOps.autocontrast(g, cutoff=1)
    if scale > 1.05:
        g = g.filter(ImageFilter.UnsharpMask(radius=1.4, percent=110, threshold=3))
    return _pad(g)


def binarized(enh: Image.Image, c: int = 12) -> Optional[Image.Image]:
    """Adaptive (local-mean) threshold: copes with coloured chat bubbles and uneven backgrounds."""
    if enh.width * enh.height > 12_000_000:
        return None                               # too big for the integral-image pass
    g = enh.filter(ImageFilter.MedianFilter(3))
    a = np.asarray(g, dtype=np.float64)
    win = max(15, (min(a.shape) // 18) | 1)
    win = min(win, 61)
    pad = win // 2
    p = np.pad(a, pad, mode="edge")
    integ = np.pad(p.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    h, w = a.shape
    s = integ[win:win + h, win:win + w] - integ[:h, win:win + w] - integ[win:win + h, :w] + integ[:h, :w]
    mean = s / (win * win)
    out = np.where(a > mean - c, 255, 0).astype(np.uint8)
    return Image.fromarray(out, "L")


def build_variant(name: str, img_rgb: Image.Image, stats: ImageStats, scale: float,
                  cache: Dict[str, Optional[Image.Image]]) -> Optional[Image.Image]:
    if name in cache:
        return cache[name]
    if name == "enhanced":
        cache[name] = enhanced(img_rgb, stats, scale)
    elif name == "binary":
        base = build_variant("enhanced", img_rgb, stats, scale, cache)
        cache[name] = binarized(base)
    elif name == "raw":
        cache[name] = _pad(_resize(img_rgb.convert("L"), scale))
    else:
        cache[name] = None
    return cache[name]
