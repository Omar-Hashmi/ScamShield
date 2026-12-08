"""Module 4 orchestrator: screenshot bytes -> OcrResult.

    bytes -> validate/decode -> enhance variants -> Tesseract (adaptive plan, time-boxed)
          -> assemble lines -> OCR clean-up -> quality assessment -> (optional) Module 3 preprocessing

Nothing is written to disk and nothing is logged beyond timings and error codes.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Dict, List, Optional, Tuple

from . import imaging
from .cleaning import assemble_text, clean_ocr_text
from .config import OcrLimits
from .engine import OcrEngine, TesseractEngine, valid_lang_code
from .errors import OcrBusyError, OcrEngineError, OcrInputError, OcrTimeoutError
from .quality import assess, script_of
from .types import OCR_VERSION, Attempt, OcrOptions, OcrResult, Word

log = logging.getLogger("scamshield.ocr")

GOOD_CONFIDENCE = 0.82      # stop trying more variants once an attempt is this good...
GOOD_MIN_WORDS = 3          # ...and has at least this many words


def _score(words: List[Word]) -> float:
    """Confidence-weighted amount of text: rewards reading *more* and reading it *better*."""
    return sum(w.conf * len(w.text) for w in words)


def _mean_conf(words: List[Word]) -> float:
    return sum(w.conf for w in words) / len(words) if words else 0.0


class OcrService:
    def __init__(self, engine: Optional[OcrEngine] = None, limits: Optional[OcrLimits] = None):
        self.limits = limits or OcrLimits.from_env()
        self.engine = engine or TesseractEngine(self.limits.tesseract_cmd)
        self._slots = threading.BoundedSemaphore(self.limits.max_concurrency)

    # ---- language selection ----------------------------------------------------
    def resolve_languages(self, requested: str) -> Tuple[List[str], bool]:
        """Return (ordered language candidates, urdu_data_missing)."""
        installed = self.engine.languages()
        requested = (requested or self.limits.default_languages or "auto").strip().lower()
        if requested in ("", "auto"):
            base = "eng" if "eng" in installed else (sorted(installed)[0] if installed else "eng")
            if "urd" in installed and base == "eng":
                return ["eng", "urd+eng"], False
            return [base], "urd" not in installed
        parts = requested.replace(",", "+").split("+")
        if not parts or len(parts) > 3 or not all(valid_lang_code(p) for p in parts):
            raise OcrInputError("Invalid OCR language selection.", code="invalid_language", http_status=400)
        missing = [p for p in parts if p not in installed]
        if missing:
            raise OcrInputError(
                f"OCR language data not installed: {', '.join(missing)}. Installed: {', '.join(sorted(installed)) or 'none'}.",
                code="language_not_installed", http_status=400)
        return ["+".join(parts)], "urd" not in installed and "urd" not in parts

    # ---- main entry ---------------------------------------------------------------
    def process(self, data: bytes, options: Optional[OcrOptions] = None) -> OcrResult:
        opts = options or OcrOptions()
        t0 = time.monotonic()
        timing: Dict[str, int] = {}
        engine_info = {"name": self.engine.name, "version": "unavailable", "languages_installed": []}

        img, stats = imaging.load_image(data, self.limits)          # raises OcrInputError
        timing["decode"] = int((time.monotonic() - t0) * 1000)
        image_info = {"width": stats.width, "height": stats.height, "format": stats.format,
                      "megapixels": stats.megapixels, "dark_background": stats.dark_background,
                      "contrast": stats.contrast}

        if not self.engine.available():
            return OcrResult(status="engine_unavailable", image=image_info, engine=engine_info,
                             warnings=["The Tesseract OCR engine is not installed or is not on PATH."],
                             quality={"score": 0.0, "level": "poor", "issues": []}, timing_ms=timing)
        engine_info.update(version=self.engine.version(), languages_installed=sorted(self.engine.languages()))

        lang_candidates, urdu_missing = self.resolve_languages(opts.languages)
        scale = imaging.plan_scale(stats.width, stats.height, self.limits)
        image_info["scale"] = round(scale, 2)

        if not self._slots.acquire(timeout=self.limits.queue_wait_s):
            raise OcrBusyError()
        try:
            best_words, attempts, best = self._run_plan(img, stats, scale, lang_candidates, t0)
        finally:
            self._slots.release()
        timing["ocr"] = int((time.monotonic() - t0) * 1000) - timing["decode"]

        t1 = time.monotonic()
        raw_text, n_words, n_lines = assemble_text(best_words)
        strip = self.limits.strip_ui_chrome if opts.strip_ui_chrome is None else opts.strip_ui_chrome
        cleaned = clean_ocr_text(raw_text, strip_ui_chrome=strip, max_chars=self.limits.max_text_chars)
        conf = _mean_conf(best_words)
        script = script_of(cleaned.text)
        languages_used = best.languages if best else ""
        quality = assess(stats, best_words, conf, scale, languages_used, urdu_missing, script)

        warnings: List[str] = []
        if conf < 0.30 and quality["level"] == "poor":
            # Tesseract can assign enough weak glyphs to random texture to make a
            # long transcript. Keep raw OCR for inspection, but never feed that
            # junk into Module 3 or scam scoring.
            cleaned.text = ""
            n_words = n_lines = 0
            warnings.append("The image was too noisy for reliable text extraction; the cleaned OCR text was omitted.")
        if urdu_missing and script in ("arabic", "mixed"):
            warnings.append("Urdu text was detected but Urdu OCR data (urd) is not installed; Urdu words may be unreadable.")
        if any(a.error for a in attempts):
            warnings.append("Some OCR attempts failed; the best successful attempt was used.")

        if not cleaned.text.strip():
            status = "no_text"
        elif conf < 0.35 or quality["level"] == "poor" and conf < 0.5:
            status = "low_quality"
        else:
            status = "ok"

        result = OcrResult(status=status, text=raw_text, clean_text=cleaned.text, confidence=conf,
                           words=n_words, lines=n_lines, languages_used=languages_used, script=script,
                           image=image_info, quality=quality, attempts=attempts, cleaning=cleaned.stats,
                           warnings=warnings, engine=engine_info, timing_ms=timing)

        if opts.preprocess and cleaned.text.strip():
            result.preprocessing = self._module3(cleaned.text, opts.redact_sensitive, result)
        timing["post"] = int((time.monotonic() - t1) * 1000)
        timing["total"] = int((time.monotonic() - t0) * 1000)
        log.info("ocr status=%s words=%s conf=%.2f attempts=%s total_ms=%s", status, n_words, conf, len(attempts), timing["total"])
        return result

    # ---- adaptive plan ---------------------------------------------------------------
    def _run_plan(self, img, stats, scale, langs: List[str], t0: float):
        cache: Dict[str, Optional[object]] = {}
        attempts: List[Attempt] = []
        best_words: List[Word] = []
        best: Optional[Attempt] = None
        deadline = t0 + self.limits.time_budget_s
        tried = set()
        timed_out = False

        def next_step() -> Optional[Tuple[str, int, str]]:
            lang0 = best.languages if best else langs[0]
            candidates = [("enhanced", 6, langs[0])]
            if len(langs) > 1:
                candidates.append(("enhanced", 6, langs[1]))
            candidates += [("enhanced", 11, lang0), ("binary", 6, lang0)]
            for c in candidates:
                if c not in tried:
                    return c
            return None

        while len(attempts) < self.limits.max_attempts:
            step = next_step()
            if step is None:
                break
            tried.add(step)
            variant, psm, lang = step
            remaining = deadline - time.monotonic()
            if remaining < 1.0:
                break
            image = imaging.build_variant(variant, img, stats, scale, cache)
            if image is None:
                continue
            ts = time.monotonic()
            try:
                words = self.engine.recognize(image, lang, psm, timeout=remaining)
            except OcrTimeoutError:
                attempts.append(Attempt(variant, lang, psm, 0, 0.0, 0.0, int((time.monotonic() - ts) * 1000), "timeout"))
                timed_out = True
                break
            except OcrEngineError as exc:
                attempts.append(Attempt(variant, lang, psm, 0, 0.0, 0.0, int((time.monotonic() - ts) * 1000), exc.code))
                continue
            att = Attempt(variant, lang, psm, len(words), _mean_conf(words), _score(words), int((time.monotonic() - ts) * 1000))
            attempts.append(att)
            if best is None or att.score > best.score:
                best, best_words = att, words
            if att.confidence >= GOOD_CONFIDENCE and att.words >= GOOD_MIN_WORDS:
                break

        if best is None:
            if timed_out:
                raise OcrTimeoutError()
            if attempts and all(a.error for a in attempts):
                raise OcrEngineError()
            # every attempt returned zero words: that is a valid "no text" outcome
            best = attempts[0] if attempts else None
        return best_words, attempts, best

    # ---- Module 3 hand-off (optional dependency) ------------------------------------------
    @staticmethod
    def _module3(text: str, redact: bool, result: OcrResult) -> Optional[dict]:
        try:
            from app.preprocessing import preprocess_text     # Module 3
        except Exception:
            result.warnings.append("Module 3 (app.preprocessing) is not installed; returned text is not language-normalised.")
            return None
        try:
            return preprocess_text(text, source="ocr", redact_sensitive=redact)
        except Exception:
            log.exception("module 3 preprocessing failed")
            result.warnings.append("Text normalisation failed; the OCR text is returned without it.")
            return None


# --------------------------------------------------------------------------- #
# Module-level convenience API (lazy singleton)
# --------------------------------------------------------------------------- #
_default: Optional[OcrService] = None
_default_lock = threading.Lock()


def get_service() -> OcrService:
    global _default
    with _default_lock:
        if _default is None:
            _default = OcrService()
        return _default


def process_screenshot(data: bytes, options: Optional[OcrOptions] = None) -> OcrResult:
    """Public entry point: `from app.ocr import process_screenshot`."""
    return get_service().process(data, options)


def ocr_health() -> dict:
    svc = get_service()
    ok = svc.engine.available()
    langs = sorted(svc.engine.languages()) if ok else []
    return {"module": "ocr", "version": OCR_VERSION, "status": "ok" if ok else "degraded",
            "engine": svc.engine.name, "engine_version": svc.engine.version() if ok else None,
            "engine_available": ok, "languages_installed": langs, "urdu_available": "urd" in langs,
            "limits": {"max_image_mb": svc.limits.max_image_bytes // (1024 * 1024),
                       "max_megapixels": svc.limits.max_megapixels, "time_budget_s": svc.limits.time_budget_s,
                       "max_concurrency": svc.limits.max_concurrency}}
