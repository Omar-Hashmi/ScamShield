"""Module 4 settings. Every limit lives here and can be overridden with environment variables.

Variable names deliberately match the ones already used by Module 2 (SCAN_MAX_IMAGE_MB,
AI_INTERNAL_KEY) so the whole system can share one .env.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _int(name: str, default: int, lo: int = 1, hi: int = 10**9) -> int:
    try:
        return max(lo, min(hi, int(os.getenv(name, default))))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float, lo: float = 0.1, hi: float = 10**6) -> float:
    try:
        return max(lo, min(hi, float(os.getenv(name, default))))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class OcrLimits:
    max_image_bytes: int = 5 * 1024 * 1024      # FR-03: one JPG/PNG/WebP up to 5 MB
    max_megapixels: float = 40.0                # decompression-bomb guard (checked from the header, before decoding)
    min_side_px: int = 24                       # anything smaller cannot contain readable text
    max_side_px: int = 4000                     # larger images are downscaled before OCR
    time_budget_s: float = 24.0                 # total OCR time; Module 2's Node client gives up at 30 s
    max_attempts: int = 4                       # engine runs per screenshot (variant x language)
    max_concurrency: int = 2                    # simultaneous Tesseract processes
    queue_wait_s: float = 5.0                   # wait for a free slot before answering "busy"
    tesseract_cmd: str = "tesseract"
    default_languages: str = "auto"
    strip_ui_chrome: bool = True
    max_text_chars: int = 20_000

    @classmethod
    def from_env(cls) -> "OcrLimits":
        return cls(
            max_image_bytes=_int("SCAN_MAX_IMAGE_MB", 5, 1, 50) * 1024 * 1024,
            max_megapixels=_float("OCR_MAX_MEGAPIXELS", 40.0, 1, 200),
            max_side_px=_int("OCR_MAX_SIDE_PX", 4000, 800, 12000),
            time_budget_s=_float("OCR_TIME_BUDGET_S", 24.0, 2, 300),
            max_attempts=_int("OCR_MAX_ATTEMPTS", 4, 1, 8),
            max_concurrency=_int("OCR_MAX_CONCURRENCY", 2, 1, 16),
            queue_wait_s=_float("OCR_QUEUE_WAIT_S", 5.0, 0.1, 120),
            tesseract_cmd=os.getenv("TESSERACT_CMD", "tesseract"),
            default_languages=os.getenv("OCR_DEFAULT_LANGUAGES", "auto"),
            strip_ui_chrome=_bool("OCR_STRIP_UI", True),
        )
