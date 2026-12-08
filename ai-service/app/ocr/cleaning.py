"""Turn raw Tesseract words into clean, detector-ready text.

Module 4 only repairs *OCR damage* (mis-read digits, broken URLs, UI furniture, glyph noise).
Language normalisation (Unicode, Urdu letters, spelling variants, masking...) is Module 3's job and
is applied afterwards - nothing here changes meaning, drops negations or removes currency values.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List

from .types import Word

_ALLOWED_PUNCT = set(".,!?:;-()/+@$%&#*'\"\u060c\u06d4\u061f\u061b=_~<>[]{}")
_ALNUM = re.compile(r"[^\W_]", re.UNICODE)


# --------------------------------------------------------------------------- #
# 1. words -> text (lines and paragraphs preserved)
# --------------------------------------------------------------------------- #
JUNK_MEAN_CONF = 0.30         # whole read averages below this: noise / texture / a photo -> keep only well-read words
JUNK_WORD_CONF = 0.50
BLURRY_MEAN_CONF = 0.45       # 0.30-0.45: blurry but possibly legible -> only drop clearly misread words
BLURRY_WORD_CONF = 0.30       # (words containing digits keep a 40% lower floor: phone numbers / amounts matter)


def _is_noise(w: Word) -> bool:
    t = w.text
    if not _ALNUM.search(t):
        # punctuation-only "words" are usually bubble edges / icons mis-read as glyphs
        return not (t in _ALLOWED_PUNCT and w.conf >= 0.6 and len(t) == 1 and t in ".,!?:;")
    return w.conf < 0.20 and len(t) <= 2


def assemble_text(words: List[Word]) -> tuple[str, int, int]:
    """Group words into lines (block/par/line) and paragraphs. Returns (text, n_words, n_lines).

    Normal screenshots keep every plausible word (recall matters: one shaky word can be the phone number).
    When the read as a whole is unreliable, only well-read words are kept so noise never reaches the detectors.
    """
    kept = [w for w in words if not _is_noise(w)]
    if kept:
        mean = sum(w.conf for w in kept) / len(kept)
        floor = JUNK_WORD_CONF if mean < JUNK_MEAN_CONF else (BLURRY_WORD_CONF if mean < BLURRY_MEAN_CONF else 0.0)
        if floor:
            kept = [w for w in kept if w.conf >= (floor * 0.6 if any(c.isdigit() for c in w.text) else floor)]
    lines: List[str] = []
    cur_key = None
    cur: List[str] = []
    out: List[str] = []
    last_par = None
    for w in kept:
        key = (w.block, w.par, w.line)
        if key != cur_key:
            if cur:
                lines.append(" ".join(cur))
            if cur_key is not None and (w.block, w.par) != last_par:
                lines.append("")                                  # paragraph break
            cur, cur_key, last_par = [], key, (w.block, w.par)
        cur.append(w.text)
    if cur:
        lines.append(" ".join(cur))
    text = "\n".join(lines)
    return text, len(kept), sum(1 for l in lines if l)


# --------------------------------------------------------------------------- #
# 2. repairs
# --------------------------------------------------------------------------- #
_TLDS = r"com|net|org|pk|xyz|top|online|site|link|click|shop|store|info|ly|io|gov|edu|co|me|app|cc"

_URL_FIXES = [
    (re.compile(r"(?i)\b(h(?:tt|xx)ps?)\s*:\s*/\s*/\s*"), lambda m: m.group(1).lower().replace("hxx", "htt") + "://"),
    (re.compile(r"(?i)\bwww\s*\.\s*(?=[a-z0-9])"), "www."),
    (re.compile(rf"(?<=[A-Za-z0-9-])\s+\.\s*(?=(?:{_TLDS})\b)"), "."),         # "bit .ly" / "site . xyz"
    (re.compile(rf"(?<=[A-Za-z0-9-])\.\s+(?=(?:{_TLDS})\b(?:/|\s|$))"), "."),   # "bit. ly/x" (lowercase only)
    (re.compile(rf"(?i)(\.(?:{_TLDS}))\s+/\s*(?=[A-Za-z0-9])"), r"\1/"),        # "bit.ly / abc"
]

_CONFUSABLE = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8", "Z": "2", "i": "1"})
_NUMTOKEN = re.compile(r"[0-9OolI|SBZi][0-9OolI|SBZi,.\-()+/]{3,}")
_AMOUNT = re.compile(r"(?i)\b((?:rs|pkr)\.?\s*|\$\s*)([0-9OolI|S][0-9OolI|S,]{2,})(?![A-Za-z])")


def _fix_digits(token: str) -> str:
    core = re.sub(r"[^0-9A-Za-z|]", "", token)
    digits = sum(c.isdigit() for c in core)
    if len(core) < 5 or digits < 3 or digits / len(core) < 0.6:
        return token                                  # not clearly a number: leave untouched
    return token.translate(_CONFUSABLE)


_PK_MOBILE = re.compile(r"(?<![\w])((?:\+\s?9\s?2|[0O])[\s-]?)(3[0-9OolI|SBZ]{2})([\s-]?)([0-9OolI|SBZ]{7})(?![\w])")


def repair_numbers(text: str) -> tuple[str, int]:
    n = 0

    def pk(m: re.Match) -> str:
        nonlocal n
        new = m.group(1).translate(_CONFUSABLE) if not m.group(1).startswith("+") else m.group(1)
        new += m.group(2).translate(_CONFUSABLE) + m.group(3) + m.group(4).translate(_CONFUSABLE)
        n += new != m.group(0)
        return new

    text = _PK_MOBILE.sub(pk, text)

    def tok(m: re.Match) -> str:
        nonlocal n
        new = _fix_digits(m.group(0))
        n += new != m.group(0)
        return new

    def amt(m: re.Match) -> str:
        nonlocal n
        raw = m.group(2)
        if not any(c.isdigit() for c in raw):
            return m.group(0)
        new = raw.translate(_CONFUSABLE)
        n += new != raw
        return m.group(1) + new

    text = _AMOUNT.sub(amt, text)
    text = _NUMTOKEN.sub(tok, text)
    return text, n


def repair_urls(text: str) -> tuple[str, int]:
    n = 0
    for rx, rep in _URL_FIXES:
        text, k = rx.subn(rep, text)
        n += k
    return text, n


# --------------------------------------------------------------------------- #
# 3. UI furniture (status bar, input box, ticks...) - whole-line matches only
# --------------------------------------------------------------------------- #
_UI_EXACT = {
    "type a message", "message", "messages", "today", "yesterday", "typing...", "typing", "online", "last seen",
    "tap to call", "camera", "search", "photo", "voice message",
}
_UI_PATTERNS = [
    re.compile(r"^\d{1,2}[:.]\d{2}\s*(?:am|pm)?$", re.I),                   # clock
    re.compile(r"^(?:[1-5]g|lte|wi-?fi|volte|5g\+)(?:\s+(?:[1-5]g|lte|wi-?fi))*$", re.I),
    re.compile(r"^\d{1,3}\s?%$"),                                            # battery
    re.compile(r"^(?:\d{1,2}[:.]\d{2}\s*(?:am|pm)?\s+)?(?:[1-5]g|lte|wi-?fi)(?:\s+\d{1,3}\s?%)?$", re.I),
    re.compile(r"^[\W_]*(?:\u2713|\u2714|v|\u221a|/)+[\W_]*$", re.I),        # delivery ticks
    re.compile(r"^messages and calls are end-to-end encrypted.*$", re.I),
]


def _is_ui_line(line: str) -> bool:
    s = line.strip().lower()
    if not s:
        return False
    if s in _UI_EXACT:
        return True
    return any(p.match(s) for p in _UI_PATTERNS)


def strip_ui(text: str) -> tuple[str, int]:
    out, removed = [], 0
    for line in text.split("\n"):
        if _is_ui_line(line):
            removed += 1
            continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip("\n"), removed


# --------------------------------------------------------------------------- #
@dataclass
class CleanedText:
    text: str
    stats: Dict[str, int] = field(default_factory=dict)


def clean_ocr_text(text: str, *, strip_ui_chrome: bool = True, max_chars: int = 20_000) -> CleanedText:
    stats = {"ui_lines_removed": 0, "number_fixes": 0, "url_fixes": 0}
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\ufeff]", "", text)
    text = "\n".join(re.sub(r"[ \t]+", " ", l).strip() for l in text.split("\n"))
    if strip_ui_chrome:
        text, stats["ui_lines_removed"] = strip_ui(text)
    text, stats["url_fixes"] = repair_urls(text)
    text, stats["number_fixes"] = repair_numbers(text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return CleanedText(text[:max_chars], stats)
