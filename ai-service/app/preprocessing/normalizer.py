"""
Character-level normalisation for English, Urdu (Arabic script) and Roman Urdu.

Rules of thumb (from the proposal, Module 3 implementation notes):
  * never delete meaningful Urdu characters, negations, currency values or URLs;
  * apply exactly the same steps in training and inference.
"""
from __future__ import annotations

import re
import unicodedata

from .lexicons import EMOJI_CATEGORIES

# --------------------------------------------------------------------------- #
# Unicode tables
# --------------------------------------------------------------------------- #
# Invisible / formatting characters that only add noise to a classifier.
_INVISIBLE = dict.fromkeys(
    [0x00AD, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0x2061, 0x2062, 0x2063, 0xFEFF,
     0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069,
     0xFE0E, 0xFE0F, 0x061C]
    + list(range(0x1F3FB, 0x1F400)),  # emoji skin-tone modifiers
    None,
)

# Arabic / Persian variants -> the Urdu letter a native Urdu typist would use.
_URDU_LETTERS = {
    0x064A: "\u06CC",  # ي Arabic yeh        -> ی Farsi/Urdu yeh
    0x0649: "\u06CC",  # ى alef maksura      -> ی
    0x06D0: "\u06CC",  # ې                   -> ی
    0x0643: "\u06A9",  # ك Arabic kaf        -> ک Urdu kaf
    0x06AA: "\u06A9",  # ڪ                   -> ک
    0x0647: "\u06C1",  # ه Arabic heh        -> ہ Urdu heh goal
    0x0629: "\u06C1",  # ة teh marbuta       -> ہ
    0x06BE: "\u06BE",  # ھ do-chashmi heh: its own Urdu letter - keep
    0x06C0: "\u06C1",  # ۀ                   -> ہ
}

# Tatweel (kashida), harakat, Quranic annotation marks. NOT removed: madda (0653),
# hamza above/below (0654/0655), because "آ" / "ئ" / "ؤ" are real Urdu letters.
_DIACRITICS = dict.fromkeys(
    list(range(0x064B, 0x0653)) + list(range(0x0656, 0x0660)) + [0x0670, 0x0640]
    + list(range(0x06D6, 0x06EE)),
    None,
)

# Arabic-Indic and Extended Arabic-Indic digits -> ASCII
_DIGITS = {0x0660 + i: str(i) for i in range(10)}
_DIGITS.update({0x06F0 + i: str(i) for i in range(10)})

_PUNCT = {
    0x060C: ",", 0x061B: ";", 0x061F: "?", 0x06D4: ".", 0x066B: ".", 0x066C: ",", 0x066A: "%",
    0x2018: "'", 0x2019: "'", 0x201A: "'", 0x201B: "'", 0x2032: "'",
    0x201C: '"', 0x201D: '"', 0x201E: '"', 0x00AB: '"', 0x00BB: '"',
    0x2013: "-", 0x2014: "-", 0x2212: "-", 0x2022: " ", 0x00B7: " ", 0x2026: "...",
}

_CHAR_TABLE = {}
_CHAR_TABLE.update(_URDU_LETTERS)
_CHAR_TABLE.update(_DIGITS)
_CHAR_TABLE.update(_PUNCT)
_CHAR_TABLE.update({k: v for k, v in _INVISIBLE.items()})
_CHAR_TABLE.update({k: v for k, v in _DIACRITICS.items()})

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_WS_RE = re.compile(r"\s+")

ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
LATIN_RE = re.compile(r"[A-Za-z]")


def normalize_unicode(text: str) -> str:
    """NFKC + Urdu letter unification + digit/punctuation mapping + invisible-char removal."""
    text = _CONTROL_RE.sub(" ", text)
    text = unicodedata.normalize("NFKC", text)  # full-width forms, ligatures, presentation forms, NBSP
    text = text.translate(_CHAR_TABLE)
    return text


def collapse_whitespace(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


# --------------------------------------------------------------------------- #
# OCR clean-up (Module 4 hands over raw Tesseract output)
# --------------------------------------------------------------------------- #
_OCR_HYPHEN_BREAK = re.compile(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])")
_OCR_STRAY = re.compile(r"(?:(?<=\s)|^)[|_~\\^`]{1,3}(?=\s|$)", re.M)


def clean_ocr_text(text: str) -> str:
    """Re-join hard-wrapped lines and drop isolated garbage glyphs from OCR output."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _OCR_HYPHEN_BREAK.sub("", text)
    text = re.sub(r"\n{2,}", "\u0001", text)       # keep paragraph breaks
    text = text.replace("\n", " ")                  # single newlines are just line wrapping
    text = text.replace("\u0001", " \n ")
    text = _OCR_STRAY.sub(" ", text)
    return text


# --------------------------------------------------------------------------- #
# Emoji handling
# --------------------------------------------------------------------------- #
_EMOJI_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"   # pictographs, emoticons, transport, supplemental
    "\u2600-\u27BF"           # misc symbols + dingbats
    "\u2B00-\u2BFF"           # arrows / stars
    "\u2300-\u23FF"           # misc technical (clocks, hourglass)
    "\u203C\u2049"            # !! and !?
    "\u25B6\u25C0\u2B05-\u2B07"
    "]"
)
_EMOJI_CAT = {ch: cat for cat, chars in EMOJI_CATEGORIES.items() for ch in chars}


def handle_emojis(text: str) -> tuple[str, int]:
    """Replace each emoji with a semantic placeholder (e.g. __emoji_money__).

    Emojis such as 💰🎁🚨 carry real scam signal, so they are converted to words
    instead of deleted. Runs of the same emoji collapse into one placeholder, but
    the total emoji count is returned for the numeric feature vector.
    """
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        count += 1
        cat = _EMOJI_CAT.get(m.group(0))
        return f" __emoji_{cat}__ " if cat else " __emoji__ "

    out = _EMOJI_RE.sub(repl, text)
    out = re.sub(r"(__emoji(?:_[a-z]+)?__)(?:\s+\1)+", r"\1", out)
    return out, count


# --------------------------------------------------------------------------- #
# Punctuation / repetition
# --------------------------------------------------------------------------- #
_REPEAT_PUNCT = re.compile(r"([!?])\1{2,}")
_LONG_DOTS = re.compile(r"\.{4,}")
_SEPARATORS = re.compile(r"[-_=*~#+<>|/\\]{3,}")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,;!?])")
_ARABIC_ELONG = re.compile(r"([\u0600-\u06FF])\1{2,}")


def tidy_punctuation(text: str) -> str:
    text = _REPEAT_PUNCT.sub(r"\1\1", text)
    text = _LONG_DOTS.sub("...", text)
    text = _SEPARATORS.sub(" ", text)
    text = _ARABIC_ELONG.sub(r"\1", text)
    return text
