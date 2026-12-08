"""OCR engines. `TesseractEngine` talks to the `tesseract` binary directly (no pytesseract needed).

* The image is piped through stdin and the result read from stdout: nothing is ever written to disk.
* No shell is involved and language codes are validated, so user input can never become a command.
* Each call has a hard timeout and the child process is killed if it overruns.
"""
from __future__ import annotations

import io
import logging
import os
import re
import subprocess
import threading
from abc import ABC, abstractmethod
from typing import FrozenSet, List, Optional

from PIL import Image

from .errors import OcrEngineError, OcrTimeoutError
from .types import Word

log = logging.getLogger("scamshield.ocr")

_LANG_RE = re.compile(r"^[A-Za-z0-9_]{2,16}$")


def valid_lang_code(code: str) -> bool:
    return bool(_LANG_RE.match(code))


class OcrEngine(ABC):
    name = "abstract"

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def languages(self) -> FrozenSet[str]: ...

    @abstractmethod
    def version(self) -> str: ...

    @abstractmethod
    def recognize(self, image: Image.Image, languages: str, psm: int, timeout: float) -> List[Word]: ...


class TesseractEngine(OcrEngine):
    name = "tesseract"

    def __init__(self, cmd: str = "tesseract"):
        self.cmd = cmd
        self._lock = threading.Lock()
        self._version: Optional[str] = None
        self._langs: Optional[FrozenSet[str]] = None
        self._available: Optional[bool] = None

    # ---- discovery (cached; cheap after the first call) -------------------------
    def _run(self, args: List[str], timeout: float = 10.0) -> subprocess.CompletedProcess:
        return subprocess.run([self.cmd, *args], capture_output=True, timeout=timeout, env=self._env(), check=False)

    @staticmethod
    def _env() -> dict:
        env = dict(os.environ)
        env.setdefault("OMP_THREAD_LIMIT", "1")   # one thread per process: predictable latency under concurrency
        return env

    def _probe(self) -> None:
        with self._lock:
            if self._available is not None:
                return
            try:
                v = self._run(["--version"])
                text = (v.stdout or v.stderr).decode("utf-8", "replace")
                self._available = v.returncode == 0
                self._version = text.splitlines()[0].strip() if text else "tesseract"
                if self._available:
                    l = self._run(["--list-langs"])
                    out = (l.stdout or b"").decode("utf-8", "replace").splitlines()
                    self._langs = frozenset(x.strip() for x in out[1:] if x.strip() and x.strip() != "osd")
            except (OSError, subprocess.SubprocessError):
                self._available = False
            self._langs = self._langs or frozenset()
            self._version = self._version or "unavailable"

    def available(self) -> bool:
        self._probe()
        return bool(self._available)

    def languages(self) -> FrozenSet[str]:
        self._probe()
        return self._langs or frozenset()

    def version(self) -> str:
        self._probe()
        return self._version or "unavailable"

    # ---- recognition -----------------------------------------------------------
    def recognize(self, image: Image.Image, languages: str, psm: int, timeout: float) -> List[Word]:
        if not all(valid_lang_code(p) for p in languages.split("+")):
            raise OcrEngineError("Invalid OCR language.", code="invalid_language", http_status=400)
        buf = io.BytesIO()
        image.save(buf, format="PNG", compress_level=1, dpi=(300, 300))
        args = ["stdin", "stdout", "-l", languages, "--psm", str(int(psm)), "--dpi", "300", "tsv"]
        try:
            proc = subprocess.run([self.cmd, *args], input=buf.getvalue(), capture_output=True,
                                  timeout=timeout, env=self._env(), check=False)
        except subprocess.TimeoutExpired as exc:
            raise OcrTimeoutError() from exc
        except OSError as exc:
            log.error("tesseract could not be started: %s", exc)
            raise OcrEngineError() from exc
        if proc.returncode != 0:
            # stderr may contain paths; keep it in the log only, never in the response.
            log.error("tesseract exited with %s: %s", proc.returncode, proc.stderr[:300].decode("utf-8", "replace"))
            raise OcrEngineError()
        return parse_tsv(proc.stdout.decode("utf-8", "replace"))


def parse_tsv(tsv: str) -> List[Word]:
    """Parse Tesseract TSV output into word records (level-5 rows with a valid confidence)."""
    words: List[Word] = []
    for i, row in enumerate(tsv.splitlines()):
        if i == 0 and row.startswith("level"):
            continue
        parts = row.split("\t", 11)         # the text column may itself contain odd characters
        if len(parts) < 12 or parts[0] != "5":
            continue
        text = parts[11].strip()
        if not text:
            continue
        try:
            conf = float(parts[10])
            if conf < 0:
                continue
            words.append(Word(text=text, conf=min(1.0, conf / 100.0), left=int(parts[6]), top=int(parts[7]),
                              width=int(parts[8]), height=int(parts[9]), block=int(parts[2]),
                              par=int(parts[3]), line=int(parts[4])))
        except ValueError:
            continue
    return words
