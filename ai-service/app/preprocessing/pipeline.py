"""
Module 3 - Multilingual preprocessing pipeline.

    raw text / OCR text
      -> Unicode + whitespace normalisation
      -> entity protection (e-mail, URL, CNIC/card/OTP masking, phone, amounts)
      -> safe handling of punctuation / emojis / elongation / obfuscation
      -> spelling-variant normalisation (Roman Urdu, Urdu script, SMS slang)
      -> normalised text + tokens
      -> language identification + code-mix heuristics

`preprocess_text()` is the single entry point used by the FastAPI service,
by the scikit-learn transformer (training) and by any other Python module, so
training and production inference can never drift apart.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from . import entities as ent
from .language import identify_language, tag_token
from .lexicons import (
    ENGLISH, ENGLISH_SLANG, LOANWORDS, NEGATIONS, ROMAN_URDU, ROMAN_VARIANTS, URDU_VARIANTS,
)
from .normalizer import (
    ARABIC_SCRIPT_RE, LATIN_RE, clean_ocr_text, collapse_whitespace, handle_emojis,
    normalize_unicode, tidy_punctuation,
)

try:  # NLTK is the proposal's recommended NLP library; fall back to `re` if absent.
    from nltk.tokenize import RegexpTokenizer as _NLTKRegexpTokenizer
except Exception:  # pragma: no cover - exercised only when NLTK is not installed
    _NLTKRegexpTokenizer = None

PREPROCESS_VERSION = "1.0.0"
DEFAULT_MAX_CHARS = 20_000
_PLACEHOLDER_BASE = 0xE100          # private-use area: one char per protected entity
_MAX_ENTITIES = 1000

# --------------------------------------------------------------------------- #
# Tokeniser (identical for training and inference)
# --------------------------------------------------------------------------- #
_PH_TOKEN = r"__[a-z]+(?:_[a-z]+)*__"
_NUM_TOKEN = r"\d+(?:[.,]\d+)+"
_WORD_TOKEN = r"[^\W_]+(?:['\-][^\W_]+)*"
_TOKEN_PATTERN = f"(?:{_PH_TOKEN})|(?:{_NUM_TOKEN})|(?:{_WORD_TOKEN})"
_ENTITY_CHUNK = re.compile(
    rf"(?:{ent.EMAIL_RE.pattern}|{ent.URL_RE.pattern}|\+\d{{8,15}})", re.IGNORECASE
)
_TOKEN_RE = re.compile(_TOKEN_PATTERN)
_NLTK_TOKENIZER = _NLTKRegexpTokenizer(_TOKEN_PATTERN) if _NLTKRegexpTokenizer else None
_EDGE_OPEN = re.compile(r"^[(\[<\"']+")


def _split_words(chunk: str) -> List[str]:
    if _NLTK_TOKENIZER is not None:
        return _NLTK_TOKENIZER.tokenize(chunk)
    return _TOKEN_RE.findall(chunk)


def tokenize(text: str, add_class_tokens: bool = False) -> List[str]:
    """Tokenise *already normalised* text.

    Words, numbers, currency values, negations, placeholders and whole URLs /
    e-mails / phone numbers are all kept as tokens - nothing is dropped, and no
    stop-words are removed. With `add_class_tokens=True` (used for ML features)
    each URL / e-mail / phone also emits a generic class token and each URL its
    domain, so a classifier can generalise across unseen links.
    """
    tokens: List[str] = []
    for raw_chunk in text.split():
        chunk = ent.split_trailing_punct(_EDGE_OPEN.sub("", raw_chunk))[0] if raw_chunk else raw_chunk
        if chunk and _ENTITY_CHUNK.fullmatch(chunk):
            tokens.append(chunk)
            if add_class_tokens:
                if "@" in chunk and "/" not in chunk:
                    tokens.append("__email__")
                elif chunk.startswith("+") and chunk[1:].isdigit():
                    tokens.append("__phone__")
                else:
                    tokens.append("__url__")
                    dom = ent.normalise_url(chunk)["domain"]
                    if dom:
                        tokens.append(f"dom_{dom}")
        else:
            tokens.extend(_split_words(raw_chunk))
    return tokens


def ml_analyzer(text: str) -> List[str]:
    """Module-level (picklable) analyzer for TfidfVectorizer / CountVectorizer.

    Emits unigrams (+ URL / phone / e-mail class tokens and URL domains) and word
    bigrams. N-grams are built here because scikit-learn ignores `ngram_range`
    when `analyzer` is a callable.
    """
    base = tokenize(text, add_class_tokens=False)
    feats = tokenize(text, add_class_tokens=True)
    feats.extend(f"{a} {b}" for a, b in zip(base, base[1:]))
    return feats


# --------------------------------------------------------------------------- #
# Word-level normalisation
# --------------------------------------------------------------------------- #
_LATIN_RUN = re.compile(r"(?<!\w)[a-z0-9@$]+(?:'[a-z]+)*(?!\w)")
_URDU_RUN = re.compile(r"[\u0600-\u06FF]+")
_DEOBF = {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
_REPEAT3 = re.compile(r"([a-z])\1{2,}")
_VOCAB = ENGLISH | ROMAN_URDU | LOANWORDS | set(ROMAN_VARIANTS.values())


def _deobfuscate(tok: str) -> Optional[str]:
    """'fr33' -> 'free', 'cl1ck' -> 'click'. Only accepted when the result is a known word."""
    if sum(c.isalpha() for c in tok) < 2 or not any(c in _DEOBF for c in tok):
        return None
    options = [[_DEOBF.get(c, c)] if c != "1" else ["i", "l"] for c in tok]
    cands = [""]
    for opts in options:
        cands = [c + o for c in cands for o in opts][:16]
    for cand in cands:
        if len(cand) >= 3 and cand.isalpha() and cand in _VOCAB:
            return cand
    return None


def _fix_elongation(tok: str) -> str:
    """'freeee' -> 'free', 'pleaseee' -> 'please', 'bohooot' -> 'bohot' (only when repeats >= 3)."""
    if not _REPEAT3.search(tok):
        return tok
    two = _REPEAT3.sub(r"\1\1", tok)
    if two in _VOCAB:
        return two
    one = _REPEAT3.sub(r"\1", tok)
    if one in _VOCAB or ROMAN_VARIANTS.get(one) in _VOCAB:
        return one
    return two


class _Notes:
    def __init__(self) -> None:
        self.items: List[str] = []
        self.counts = {"deobfuscated": 0, "elongations": 0, "variants": 0, "slang": 0}

    def add(self, kind: str, before: str, after: str) -> None:
        self.counts[kind] += 1
        if len(self.items) < 25:
            self.items.append(f"{before}->{after}")


def _normalise_latin_token(tok: str, notes: _Notes) -> str:
    if not any(c.isalpha() for c in tok):
        return tok
    orig = tok
    if tok in ENGLISH_SLANG:
        out = ENGLISH_SLANG[tok]
        notes.add("slang", orig, out)
        return out
    deob = _deobfuscate(tok) if tok not in _VOCAB else None
    if deob:
        notes.add("deobfuscated", orig, deob)
        tok = deob
    fixed = _fix_elongation(tok)
    if fixed != tok:
        notes.add("elongations", tok, fixed)
        tok = fixed
    if tok in ENGLISH_SLANG and tok != orig:
        tok = ENGLISH_SLANG[tok]
    if tok not in ENGLISH:
        canon = ROMAN_VARIANTS.get(tok)
        if canon and canon != tok:
            notes.add("variants", tok, canon)
            tok = canon
    return tok


def _normalise_words(text: str, notes: _Notes) -> str:
    text = _LATIN_RUN.sub(lambda m: _normalise_latin_token(m.group(0), notes), text)

    def urdu(m: re.Match) -> str:
        w = m.group(0)
        canon = URDU_VARIANTS.get(w)
        if canon and canon != w:
            notes.add("variants", w, canon)
            return canon
        return w

    return _URDU_RUN.sub(urdu, text)


# --------------------------------------------------------------------------- #
# Core cleaning (shared by the API, the sklearn transformer and the tests)
# --------------------------------------------------------------------------- #
@dataclass
class _Cleaned:
    clean_text: str = ""
    truncated: bool = False
    original_length: int = 0
    emoji_count: int = 0
    exclamations: int = 0
    questions: int = 0
    upper_ratio: float = 0.0
    sensitive: Dict[str, int] = field(default_factory=lambda: {"cnic": 0, "card": 0, "otp": 0})
    sensitive_categories: List[str] = field(default_factory=list)
    urls: List[dict] = field(default_factory=list)
    emails: List[str] = field(default_factory=list)
    phones: List[dict] = field(default_factory=list)
    amounts: List[dict] = field(default_factory=list)
    notes: _Notes = field(default_factory=_Notes)


def _clean(text, source: str = "text", redact: bool = True, max_chars: int = DEFAULT_MAX_CHARS) -> _Cleaned:
    out = _Cleaned()
    if text is None:
        text = ""
    if not isinstance(text, str):
        text = str(text)
    out.original_length = len(text)
    if len(text) > max_chars:
        text = text[:max_chars]
        out.truncated = True

    if source == "ocr":
        text = clean_ocr_text(text)
    text = normalize_unicode(text)

    # Signals that lower-casing / punctuation tidying would destroy.
    letters = LATIN_RE.findall(text)
    out.upper_ratio = round(sum(c.isupper() for c in letters) / len(letters), 3) if len(letters) >= 5 else 0.0
    out.exclamations = text.count("!")
    out.questions = text.count("?")

    text = ent.refang(text)

    # ---- protect entities behind single private-use characters ------------------
    store: List[str] = []   # index -> text restored into the clean output

    def protect(restored: str, trailing: str = "") -> str:
        if len(store) >= _MAX_ENTITIES:
            return restored + trailing
        store.append(restored)
        return f" {chr(_PLACEHOLDER_BASE + len(store) - 1)} {trailing}"

    def email_sub(m: re.Match) -> str:
        addr = m.group(0).lower().rstrip(".")
        out.emails.append(addr)
        return protect(addr)

    def url_sub(m: re.Match) -> str:
        raw, trailing = ent.split_trailing_punct(m.group(0))
        if not raw or not ent._domain_ok(raw):
            return m.group(0)
        info = ent.normalise_url(raw)
        out.urls.append(info)
        return protect(str(info["normalized"]).lower(), trailing)

    text = ent.EMAIL_RE.sub(email_sub, text)
    text = ent.URL_RE.sub(url_sub, text)

    # Secret-like values are always masked in returned text, even when a caller
    # disables optional redaction. The flag remains accepted for API compatibility.
    out.sensitive_categories = ent.detect_sensitive_categories(text)
    text, out.sensitive = ent.redact_sensitive(text)

    def phone_sub(m: re.Match) -> str:
        info = ent.normalise_phone(m.group(0))
        if not info:
            return m.group(0)
        out.phones.append({"raw": m.group(0).strip(), **info})
        return protect(info["normalized"])

    text = ent.PHONE_RE.sub(phone_sub, text)

    def amount_sub(m: re.Match) -> str:
        info = ent.parse_amount(m)
        out.amounts.append(info)
        if info["currency"] and info["value"] is not None:
            return f" {info['currency']} {info['value']} "   # "Rs.5,000" -> "pkr 5000"
        return m.group(0)

    text = ent.AMOUNT_RE.sub(amount_sub, text)

    # ---- surface normalisation ------------------------------------------------------
    text = text.lower()
    text, out.emoji_count = handle_emojis(text)
    text = tidy_punctuation(text)
    text = _normalise_words(text, out.notes)

    # ---- restore entities in canonical form ------------------------------------------
    if store:
        text = re.sub(
            "[\ue100-\uf8ff]",
            lambda m: f" {store[ord(m.group(0)) - _PLACEHOLDER_BASE]} " if ord(m.group(0)) - _PLACEHOLDER_BASE < len(store) else " ",
            text,
        )
    text = collapse_whitespace(text)
    text = re.sub(r"(?<=[^\s,;!?.])\s+([,;!?.)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    out.clean_text = text
    return out


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def _features(c: _Cleaned, tokens: List[str]) -> Dict[str, object]:
    text = c.clean_text
    n_chars = max(1, len(text))
    return {
        "char_count": len(text),
        "token_count": len(tokens),
        "digit_ratio": round(sum(ch.isdigit() for ch in text) / n_chars, 3),
        "uppercase_ratio": c.upper_ratio,
        "exclamation_count": c.exclamations,
        "question_count": c.questions,
        "emoji_count": c.emoji_count,
        "url_count": len(c.urls),
        "shortened_url_count": sum(1 for u in c.urls if u.get("is_shortened")),
        "email_count": len(c.emails),
        "phone_count": len(c.phones),
        "amount_count": len(c.amounts),
        "negation_count": sum(1 for t in tokens if t in NEGATIONS),
        "has_urdu_script": bool(ARABIC_SCRIPT_RE.search(text)),
        "has_latin_script": bool(LATIN_RE.search(text)),
    }


def preprocess_text(
    text: str,
    source: str = "text",
    redact_sensitive: bool = True,
    include_token_tags: bool = False,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> Dict[str, object]:
    """Run the full Module 3 pipeline and return a JSON-serialisable dict.

    Args:
        text: raw user text, or raw OCR output from Module 4.
        source: "text" (default) or "ocr" (re-joins hard-wrapped lines, removes glyph noise).
        redact_sensitive: legacy option retained for compatibility; secret-like values are
            always masked in returned text, even when this is False.
        include_token_tags: add per-token language tags to the result (debugging / UI).
    """
    if source not in ("text", "ocr"):
        raise ValueError("source must be 'text' or 'ocr'")
    c = _clean(text, source=source, redact=redact_sensitive, max_chars=max_chars)
    tokens = tokenize(c.clean_text)
    # Script / language evidence must come from natural-language tokens only.
    words_only = " ".join(t for t in tokens if tag_token(t) != "skip")
    lang = identify_language(tokens, words_only)
    if not include_token_tags:
        lang = {k: v for k, v in lang.items() if k != "token_tags"}
    return {
        "version": PREPROCESS_VERSION,
        "source": source,
        "original_length": c.original_length,
        "truncated": c.truncated,
        "clean_text": c.clean_text,
        "tokens": tokens,
        "language": lang,
        "entities": {
            "urls": c.urls, "emails": c.emails, "phones": c.phones, "amounts": c.amounts,
            "sensitive_categories": c.sensitive_categories,
            "sensitive_values": dict(c.sensitive),
        },
        "sensitive": {**c.sensitive, "redacted": bool(any(c.sensitive.values()))},
        "features": _features(c, tokens),
        "normalization": {**c.notes.counts, "examples": c.notes.items},
    }


def clean_text_only(text: str, source: str = "text", redact_sensitive: bool = True,
                    max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Fast path for training / inference; secret-like values are always masked."""
    return _clean(text, source=source, redact=redact_sensitive, max_chars=max_chars).clean_text


def preprocess_batch(texts: Iterable[str], **kwargs) -> List[Dict[str, object]]:
    return [preprocess_text(t, **kwargs) for t in texts]
