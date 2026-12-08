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


class RuleConfigurationError(ValueError):
    """Raised when a rule file is malformed or unsafe to use."""


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", value)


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
        match = rule["regex"].search(_normalise(text))
        if not match:
            continue
        # Match text is retained as exact rule evidence; normalization is used only
        # on a temporary copy and never changes the submitted/OCR text.
        excerpt = match.group(0)
        hits.append({"rule_id": rule["id"], "category": rule["category"],
                     "severity": rule["severity"], "evidence": excerpt or match.group(0)})
    return {"rule_hits": hits,
            "categories": sorted({hit["category"] for hit in hits}),
            "truncated": len(original) > MAX_TEXT_CHARS,
            "rules_version": "1"}
