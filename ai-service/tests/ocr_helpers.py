import os
import sys
import unittest
from typing import Callable, FrozenSet, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))

from app.ocr.config import OcrLimits  # noqa: E402
from app.ocr.engine import OcrEngine, TesseractEngine  # noqa: E402
from app.ocr.errors import OcrEngineError, OcrTimeoutError  # noqa: E402
from app.ocr.types import Word  # noqa: E402

REAL_ENGINE = TesseractEngine()
HAS_TESSERACT = REAL_ENGINE.available() and "eng" in REAL_ENGINE.languages()
needs_tesseract = unittest.skipUnless(HAS_TESSERACT, "Tesseract with English data is not installed")


def W(text, conf=0.95, block=1, par=1, line=1):
    return Word(text=text, conf=conf, block=block, par=par, line=line)


def words(sentence, conf=0.95):
    return [W(t, conf) for t in sentence.split()]


class FakeEngine(OcrEngine):
    """Scripted engine: each recognize() call pops the next response (a word list or an exception)."""
    name = "fake"

    def __init__(self, responses: List, langs=("eng",), available=True, delay=0.0):
        self.responses = list(responses)
        self.langs = frozenset(langs)
        self._available = available
        self.calls = []
        self.delay = delay

    def available(self): return self._available
    def languages(self) -> FrozenSet[str]: return self.langs
    def version(self): return "fake 1.0"

    def recognize(self, image, languages, psm, timeout):
        import time
        self.calls.append({"languages": languages, "psm": psm, "timeout": timeout, "size": image.size})
        if self.delay:
            time.sleep(self.delay)
        r = self.responses.pop(0) if self.responses else []
        if isinstance(r, Exception):
            raise r
        return r


def limits(**kw) -> OcrLimits:
    base = dict(time_budget_s=20.0, queue_wait_s=0.5, max_concurrency=2)
    base.update(kw)
    return OcrLimits(**base)
