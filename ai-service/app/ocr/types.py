from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

OCR_VERSION = "1.0.0"


@dataclass
class Word:
    text: str
    conf: float                     # 0..1
    left: int = 0
    top: int = 0
    width: int = 0
    height: int = 0
    block: int = 0
    par: int = 0
    line: int = 0


@dataclass
class Attempt:
    variant: str                    # "enhanced" | "binary" | "raw"
    languages: str                  # e.g. "eng" or "urd+eng"
    psm: int
    words: int
    confidence: float
    score: float
    ms: int
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"variant": self.variant, "languages": self.languages, "psm": self.psm, "words": self.words,
                "confidence": round(self.confidence, 3), "score": round(self.score, 1), "ms": self.ms,
                **({"error": self.error} if self.error else {})}


@dataclass
class OcrOptions:
    languages: str = "auto"         # "auto" | "eng" | "urd" | "urd+eng" ...
    preprocess: bool = True         # run Module 3 on the cleaned text when it is installed
    redact_sensitive: bool = True   # Module 3 masks CNIC / card / OTP in `preprocessing.clean_text`
    include_text: bool = True       # False -> return metrics only (no OCR text in the response)
    strip_ui_chrome: Optional[bool] = None   # None -> use the service default


@dataclass
class OcrResult:
    status: str                     # ok | low_quality | no_text | engine_unavailable
    text: str = ""                  # raw OCR text, lines kept
    clean_text: str = ""            # Module 4 cleaned text  <- hand THIS to detectors
    confidence: float = 0.0         # 0..1 mean word confidence of the chosen attempt
    words: int = 0
    lines: int = 0
    languages_used: str = ""
    script: str = "none"            # latin | arabic | mixed | none
    image: Dict[str, Any] = field(default_factory=dict)
    quality: Dict[str, Any] = field(default_factory=dict)
    attempts: List[Attempt] = field(default_factory=list)
    cleaning: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    preprocessing: Optional[Dict[str, Any]] = None   # Module 3 output (source="ocr") or None
    timing_ms: Dict[str, int] = field(default_factory=dict)
    engine: Dict[str, Any] = field(default_factory=dict)

    # ---- hand-off helpers (Module 5 / detectors) ---------------------------------
    @property
    def detection_text(self) -> str:
        """The text detectors should analyse (Module 4-cleaned; Module 3 is applied by the detector itself)."""
        return self.clean_text

    def for_detection(self) -> tuple[str, float]:
        """(text, ocr_confidence) - exactly the arguments of Module 5's analyze_screenshot_text()."""
        return self.clean_text, float(self.confidence)

    def to_dict(self, include_text: bool = True) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "version": OCR_VERSION,
            "status": self.status,
            "confidence": round(self.confidence, 3),
            "words": self.words,
            "lines": self.lines,
            "languages_used": self.languages_used,
            "script": self.script,
            "image": self.image,
            "quality": self.quality,
            "attempts": [a.to_dict() for a in self.attempts],
            "cleaning": self.cleaning,
            "warnings": self.warnings,
            "timing_ms": self.timing_ms,
            "engine": self.engine,
            "text_returned": include_text,
        }
        if include_text:
            d["text"] = self.text
            d["clean_text"] = self.clean_text
            d["preprocessing"] = self.preprocessing
        return d
