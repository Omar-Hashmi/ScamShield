"""
Language identification for English (en), Urdu script (ur) and Roman Urdu (roman_ur),
with word-level tagging and a code-mixing decision.

Why not a generic detector (langdetect / fastText)?  Roman Urdu is Urdu written in
Latin letters, so off-the-shelf detectors label it as English, Hindi, Indonesian or
Swahili at random. A script check + curated lexicons is deterministic, has no
download step, and is good enough for the heuristics the proposal calls for.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Dict, List, Tuple

from .lexicons import (
    AMBIGUOUS, BRANDS, ENGLISH, ENGLISH_SUFFIXES, LOANWORDS, ROMAN_SUFFIXES, ROMAN_URDU,
)
from .normalizer import ARABIC_SCRIPT_RE, LATIN_RE

LANG_LABELS = {
    "en": "English",
    "ur": "Urdu",
    "roman_ur": "Roman Urdu",
    "unknown": "Unknown",
}

_ARABIC_TOKEN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_CURRENCY_CODES = {"pkr", "usd", "aed", "sar", "gbp", "eur", "usdt"}
_PLACEHOLDER = re.compile(r"^__[a-z_]+__$")
_NUMERIC = re.compile(r"^[\d.,+\-:/%]+$")
_ENTITY_TOKEN = re.compile(r"^(?:https?://|ftp://|www\.|\+\d{7,15}$)|@|\.(?:[a-z]{2,6})(?:[/:?#]|$)", re.I)


def _in_english(tok: str) -> bool:
    if tok in ENGLISH:
        return True
    for suf in ("s", "es", "ed", "d", "ing", "ly"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3 and tok[: -len(suf)] in ENGLISH:
            return True
    if tok.endswith("ing") and len(tok) > 5 and tok[:-3] + "e" in ENGLISH:
        return True
    return False


def tag_token(tok: str) -> str:
    """Return one of: en, roman_ur, ur, neutral, unk, skip."""
    if not tok or tok in _CURRENCY_CODES or _PLACEHOLDER.match(tok) or _NUMERIC.match(tok) or _ENTITY_TOKEN.search(tok):
        return "skip"
    if _ARABIC_TOKEN.search(tok):
        return "ur"
    t = tok.lower().strip("'-")
    if not LATIN_RE.search(t):
        return "skip"
    if t in BRANDS or t in AMBIGUOUS or t in LOANWORDS:
        return "neutral"
    if t in ROMAN_URDU:
        return "roman_ur"
    if _in_english(t):
        return "en"
    if len(t) >= 6 and t.endswith(ROMAN_SUFFIXES):
        return "roman_ur"
    if len(t) >= 5 and t.endswith(ENGLISH_SUFFIXES):
        return "en"
    return "unk"


def _script_of(text: str) -> str:
    ar = len(ARABIC_SCRIPT_RE.findall(text))
    la = len(LATIN_RE.findall(text))
    if ar == 0 and la == 0:
        return "none"
    if ar and la:
        minor = min(ar, la) / (ar + la)
        return "mixed" if minor >= 0.05 else ("arabic" if ar > la else "latin")
    return "arabic" if ar else "latin"


def identify_language(tokens: List[str], text: str = "") -> Dict[str, object]:
    """Identify the dominant language and code-mixing from tokens of CLEAN text."""
    tags: List[Tuple[str, str]] = [(t, tag_token(t)) for t in tokens]
    counts = Counter(tag for _, tag in tags)
    evidence = {k: counts.get(k, 0) for k in ("en", "roman_ur", "ur")}
    total = sum(evidence.values())
    script = _script_of(text or " ".join(tokens))

    distribution = {k: (round(v / total, 3) if total else 0.0) for k, v in evidence.items()}

    if total == 0:
        # No usable lexical evidence: fall back on script only, with low confidence.
        if script == "arabic":
            code, conf = "ur", 0.6
        elif script == "latin":
            code, conf = "en", 0.3   # could just as well be a name / acronym / unknown Roman Urdu
        elif script == "mixed":
            code, conf = "ur", 0.3
        else:
            code, conf = "unknown", 0.0
        return _result(code, conf, False, [code] if code != "unknown" else [], script, distribution, evidence, tags)

    dominant = max(evidence, key=lambda k: (evidence[k], k == "ur", k == "roman_ur"))
    share = evidence[dominant] / total
    minority = {k: v for k, v in evidence.items() if k != dominant and v > 0}
    minority_total = sum(minority.values())
    minority_share = minority_total / total

    code_mixed = (minority_total >= 2 and minority_share >= 0.2) or (minority_total >= 1 and minority_share >= 0.25)
    present = [dominant] + [k for k, _ in sorted(minority.items(), key=lambda kv: -kv[1])] if code_mixed else [dominant]

    # Confidence grows with the dominant share and with the amount of evidence.
    length_factor = min(1.0, 0.4 + 0.12 * total)
    confidence = round(share * length_factor, 2)

    # Latin text with only Roman Urdu *or* English evidence but a lot of unknown words is less certain.
    unk = counts.get("unk", 0)
    if unk and unk / max(1, total + unk) > 0.5:
        confidence = round(confidence * 0.7, 2)

    return _result(dominant, confidence, code_mixed, present, script, distribution, evidence, tags)


def _result(code, confidence, code_mixed, present, script, distribution, evidence, tags):
    mix_label = None
    label = LANG_LABELS[code]
    if code_mixed and len(present) > 1:
        mix_label = " + ".join(LANG_LABELS[p] for p in present)
        label = f"Code-mixed ({mix_label})"
    return {
        "code": code,
        "label": label,
        "confidence": confidence,
        "code_mixed": bool(code_mixed),
        "mix": present if code_mixed else [],
        "script": script,
        "distribution": distribution,
        "token_counts": dict(evidence),
        "token_tags": [{"token": t, "lang": g} for t, g in tags],
    }
