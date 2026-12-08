"""Safe, configurable rule matching. This layer records evidence; it does not
make a fraud determination or alter the established Module 2 risk score.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

DEFAULT_RULES = Path(__file__).with_name("config") / "scam_rules.json"
MAX_TEXT_CHARS = 20_000
MAX_RULES = 500
_CNIC_VALUE = re.compile(r"(?<!\d)\d{5}[ -]?\d{7}[ -]?\d(?!\d)")
_LONG_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){11,18}\d(?!\d)")
_CODE_VALUE = re.compile(
    r"(?i)(\b(?:otp|one[ -]?time (?:password|code)|verification code|security code|sms code|pin|passcode)\b\D{0,18})(\d{4,8})(?!\d)"
)
_URL_QUERY = re.compile(r"((?:https?://|www\.)[^\s?#]+)\?[^\s#]+", re.IGNORECASE)


def _redact_excerpt(value: str) -> str:
    value = _CNIC_VALUE.sub("[redacted ID]", value)
    value = _LONG_NUMBER.sub("[redacted number]", value)
    value = _CODE_VALUE.sub(r"\1[redacted code]", value)
    return _URL_QUERY.sub(r"\1?[redacted query]", value)


class RuleConfigurationError(ValueError):
    """Raised when a rule file is malformed or unsafe to use."""


def _normalise_with_offsets(value: str) -> tuple[str, list[tuple[int, int]]]:
    """Normalize for matching while retaining each normalized character's source span."""
    units: list[tuple[str, int, int]] = []
    for index, char in enumerate(value):
        if unicodedata.combining(char) and units:
            previous, start, _ = units[-1]
            units[-1] = (previous + char, start, index + 1)
        else:
            units.append((char, index, index + 1))

    chars: list[str] = []
    offsets: list[tuple[int, int]] = []
    for unit, start, end in units:
        folded = unicodedata.normalize("NFKC", unit).casefold()
        for char in folded:
            if char.isspace():
                if chars and chars[-1] == " ":
                    offsets[-1] = (offsets[-1][0], end)
                else:
                    chars.append(" ")
                    offsets.append((start, end))
            else:
                chars.append(char)
                offsets.append((start, end))
    return "".join(chars), offsets


def _sentence_excerpt(text: str, start: int, end: int, limit: int = 240) -> str:
    boundaries = ".!?\n\r۔؟؛"
    left = max((text.rfind(mark, 0, start) for mark in boundaries), default=-1) + 1
    stops = [position for mark in boundaries if (position := text.find(mark, end)) >= 0]
    right = min(stops) + 1 if stops else len(text)
    excerpt = text[left:right].strip()
    if len(excerpt) <= limit:
        return excerpt
    local_start, local_end = start - left, end - left
    begin = max(0, local_start - max(0, (limit - (local_end - local_start)) // 2))
    finish = min(len(excerpt), begin + limit)
    begin = max(0, finish - limit)
    return ("…" if begin else "") + excerpt[begin:finish] + ("…" if finish < len(excerpt) else "")


def find_pattern_evidence(text: str, pattern: re.Pattern[str], limit: int = 2) -> list[dict[str, str]]:
    """Find original source phrases and their containing sentences for a compiled pattern."""
    text = text[:MAX_TEXT_CHARS]
    normalized, offsets = _normalise_with_offsets(text)
    found: list[dict[str, str]] = []
    for match in pattern.finditer(normalized):
        if match.start() >= len(offsets) or match.end() == 0:
            continue
        start, end = offsets[match.start()][0], offsets[match.end() - 1][1]
        matched_text = _redact_excerpt(text[start:end].strip())
        sentence = _redact_excerpt(_sentence_excerpt(text, start, end))
        found.append({"matched_text": matched_text, "evidence": sentence or matched_text})
        if len(found) >= limit:
            break
    return found


@lru_cache(maxsize=8)
def _compiled(path: str, modified: int, size: int) -> tuple[dict[str, Any], ...]:
    del modified, size  # cache invalidation keys
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuleConfigurationError(f"Cannot load rule configuration: {exc}") from exc
    if not isinstance(data, list) or len(data) > MAX_RULES:
        raise RuleConfigurationError(f"Rules must be a list of at most {MAX_RULES} entries.")
    seen: set[str] = set()
    compiled = []
    for index, rule in enumerate(data):
        if not isinstance(rule, dict):
            raise RuleConfigurationError(f"Rule {index} must be an object.")
        rule_id, pattern = rule.get("id"), rule.get("pattern")
        if not isinstance(rule_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,79}", rule_id):
            raise RuleConfigurationError(f"Rule {index} has an invalid id.")
        if rule_id in seen:
            raise RuleConfigurationError(f"Duplicate rule id: {rule_id}")
        seen.add(rule_id)
        if not isinstance(pattern, str) or not pattern or len(pattern) > 500:
            raise RuleConfigurationError(f"Rule {rule_id} has an invalid pattern.")
        category, severity = rule.get("category"), rule.get("severity")
        if not isinstance(category, str) or severity not in {"low", "medium", "high"}:
            raise RuleConfigurationError(f"Rule {rule_id} has invalid category or severity.")
        if not isinstance(rule.get("enabled", True), bool):
            raise RuleConfigurationError(f"Rule {rule_id} enabled must be boolean.")
        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            raise RuleConfigurationError(f"Rule {rule_id} has an invalid regex: {exc}") from exc
        compiled.append({**rule, "regex": regex, "enabled": rule.get("enabled", True)})
    return tuple(compiled)


def load_rules(path: str | Path | None = None) -> tuple[dict[str, Any], ...]:
    """Load and validate configured rules; invalid configuration is explicit."""
    resolved = Path(path or DEFAULT_RULES).resolve()
    try:
        stat = resolved.stat()
    except OSError as exc:
        raise RuleConfigurationError(f"Rule configuration is unavailable: {resolved}") from exc
    return _compiled(str(resolved), stat.st_mtime_ns, stat.st_size)


def analyze_rules(text: str | None, *, path: str | Path | None = None) -> dict[str, Any]:
    """Return each enabled rule hit once, preserving original text and excerpts."""
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise TypeError("Module 5 input must be text or None.")
    original = text
    text = text[:MAX_TEXT_CHARS]
    hits: list[dict[str, Any]] = []
    for rule in load_rules(path):
        if not rule["enabled"]:
            continue
        matched = find_pattern_evidence(text, rule["regex"], limit=1)
        if not matched:
            continue
        hits.append({"rule_id": rule["id"], "category": rule["category"],
                     "severity": rule["severity"], **matched[0]})
    return {"rule_hits": hits,
            "categories": sorted({hit["category"] for hit in hits}),
            "truncated": len(original) > MAX_TEXT_CHARS,
            "rules_version": "1"}
