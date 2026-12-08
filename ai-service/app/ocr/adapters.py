"""Glue for the rest of the system. Nothing here changes other modules - it only *shapes* data for them.

`to_analysis_result()` returns the exact dict shape of Module 2's `AnalysisResult`
(verdict, risk_score, confidence, language, reasons, signals), so the existing
`/analyze/image` route can be backed by Module 4 + Module 5 with a three-line change (see CONNECT.md).
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from .types import OcrResult

Detector = Callable[[str, float], Dict[str, Any]]    # e.g. Module 5: analyze_screenshot_text(text, ocr_confidence)


def _ocr_signals(r: OcrResult) -> Dict[str, Any]:
    return {"ocr_status": r.status, "ocr_confidence": round(r.confidence, 2), "ocr_quality": r.quality.get("level"),
            "ocr_words": r.words, "ocr_languages": r.languages_used, "ocr_text_retained": False}


def to_analysis_result(r: OcrResult, detector: Optional[Detector] = None) -> Dict[str, Any]:
    base_signals = {"method": "screenshot_ocr", **_ocr_signals(r)}

    if r.status == "engine_unavailable":
        return {"verdict": "unknown", "risk_score": None, "confidence": 0.0, "language": None,
                "reasons": ["The Tesseract OCR engine is not installed or is not on PATH. Install it to analyze screenshot text."],
                "signals": {**base_signals, "ocr_available": False}}

    if r.status == "no_text":
        return {"verdict": "unknown", "risk_score": None, "confidence": 0.0, "language": None,
                "reasons": ["No readable message text was found in the screenshot. Try a clearer image or paste the message."],
                "signals": {**base_signals, "ocr_available": True}}

    if detector is None:
        return {"verdict": "unknown", "risk_score": None, "confidence": 0.0,
                "language": (r.preprocessing or {}).get("language", {}).get("code"),
                "reasons": ["Text was extracted from the screenshot but no detection module is connected yet."],
                "signals": {**base_signals, "ocr_available": True}}

    text, conf = r.for_detection()
    result = dict(detector(text, conf))
    result.setdefault("reasons", [])
    result["reasons"] = list(result["reasons"])
    if r.quality.get("level") == "poor" or r.status == "low_quality":
        result["reasons"].append("The screenshot was hard to read, so this assessment is less reliable.")
    result["signals"] = {**(result.get("signals") or {}), **_ocr_signals(r)}
    return result


def error_to_analysis_result(exc: Exception) -> Dict[str, Any]:
    """Turn a user-fixable OcrInputError (damaged / unsupported / too small image...) into an 'unknown' result.

    Module 2 reports every non-200 answer from the AI service as a generic 502, so input problems the user can
    fix are better returned as a normal result that carries the reason (never as 'safe').
    """
    message = getattr(exc, "public_message", None) or "The screenshot could not be read. Try a clearer image or paste the message text."
    return {"verdict": "unknown", "risk_score": None, "confidence": 0.0, "language": None, "reasons": [message],
            "signals": {"method": "screenshot_ocr", "ocr_available": True, "ocr_status": "rejected",
                        "ocr_error": getattr(exc, "code", "invalid_image"), "ocr_text_retained": False}}
