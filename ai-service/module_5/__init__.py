"""Module 5: configurable, explainable rule evidence for scam analysis."""

from .engine import RuleConfigurationError, analyze_rules, find_pattern_evidence, load_rules

__all__ = ["RuleConfigurationError", "analyze_rules", "find_pattern_evidence", "load_rules"]
