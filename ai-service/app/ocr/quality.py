"""Quality assessment: tells the user (and Module 9's confidence logic) how far to trust the OCR text."""
from __future__ import annotations

from typing import Any, Dict, List

from .imaging import ImageStats
from .types import Word


def script_of(text: str) -> str:
    ar = sum(1 for c in text if "\u0600" <= c <= "\u06ff" or "\u0750" <= c <= "\u077f" or "\ufb50" <= c <= "\ufeff")
    la = sum(1 for c in text if c.isascii() and c.isalpha())
    if not ar and not la:
        return "none"
    if ar and la:
        return "mixed" if min(ar, la) / (ar + la) >= 0.08 else ("arabic" if ar > la else "latin")
    return "arabic" if ar else "latin"


def assess(stats: ImageStats, words: List[Word], confidence: float, scale: float,
           languages_used: str, urdu_missing: bool, script: str) -> Dict[str, Any]:
    issues: List[str] = []
    n = len(words)
    low_ratio = (sum(1 for w in words if w.conf < 0.5) / n) if n else 1.0
    short_side = min(stats.width, stats.height)

    res = min(1.0, short_side / 600.0)
    contrast = min(1.0, stats.contrast / 45.0)
    score = 0.55 * confidence + 0.20 * (1 - low_ratio) + 0.15 * res + 0.10 * contrast
    if n == 0:
        score = 0.0

    if short_side < 400 or stats.width < 500:
        issues.append("The image is small, so text may be misread. Use the original screenshot, not a resized or forwarded copy.")
    if stats.contrast < 25:
        issues.append("The image has low contrast. Increase brightness or take the screenshot again.")
    if n and low_ratio > 0.35:
        issues.append("Many words were read with low confidence. Check the extracted text against the original message.")
    if n and n < 4:
        issues.append("Very little text was found, so the analysis has little context.")
    if urdu_missing and script in ("arabic", "mixed"):
        issues.append("Urdu text was detected but the Urdu OCR language data (urd) is not installed on the server.")
    if scale > 1.05:
        issues.append("The image was enlarged before reading; small print may be less accurate.")

    level = "poor" if score < 0.5 else ("fair" if score < 0.75 else "good")
    return {"score": round(score, 3), "level": level, "low_confidence_word_ratio": round(low_ratio, 3),
            "issues": issues}
