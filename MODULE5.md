# Module 5: Rule-based scam evidence

Module 5 adds a configurable rule layer to the existing text assessment. It records named rule IDs, categories, severity, and matching text as structured evidence. The existing contextual detector and scoring remain responsible for the verdict; a dictionary match does not establish fraud.

## Data flow

Text scans enter `detectors.analyze_text`. That function preserves the submitted string, runs Module 5 rules against a temporary Unicode NFKC/casefolded copy, and includes the result under `signals.module_5`. Screenshot scans go through Module 4 OCR and then `analyze_screenshot_text`, which calls the same analysis flow. Module 3 preprocessing and the English SMS model continue to contribute through their existing paths. The backend result normalization retains `signals` and `reasons`.

```text
text input ─┐
Module 4 OCR ├─> Module 3 preprocessing + existing contextual detector ─> Module 5 evidence ─> result
            └─────────────────────────────────────────────────────────────┘
```

## Files

- `ai-service/module_5/engine.py`: Unicode normalization, configuration validation, and rule execution.
- `ai-service/module_5/config/scam_rules.json`: unique, categorized and severity-tagged rules.
- `ai-service/tests/test_module_5.py`: rule, Unicode, validation, and integration coverage.

## Result format

```json
{"rule_hits":[{"rule_id":"financial-upfront-fee","category":"financial","severity":"high","evidence":"processing fee"}],"categories":["financial"],"truncated":false,"rules_version":"1"}
```

Rules match each identifier at most once per message. Inputs are bounded to 20,000 characters, the same limit as the established analyzer. Empty or missing text yields no hits; non-text values are rejected. Configuration is validated for JSON shape, unique IDs, category, severity, enabled flag, and regex compile errors. Rule patterns are developer-maintained and never constructed from message contents.

## Managing rules

Edit `config/scam_rules.json`. Each item requires a unique lowercase `id`, `category`, `severity` (`low`, `medium`, or `high`), `enabled`, and Python regular-expression `pattern`. Keep expressions simple. Use `\\b` for English word boundaries and test Urdu and mixed-script patterns with representative Unicode text. Invalid or missing rule files raise a configuration error rather than silently dropping detection. Restart the AI service after changing rules.

Module 5 records evidence but does not independently change risk scores. The existing detector continues to use contextual patterns, anti-scam warning handling, link structure, and (for applicable English SMS) its bundled model. This avoids adding weight to isolated generic words. Evidence can miss novel language, deliberate obfuscation, OCR errors, sarcasm, and absent context. English and Urdu coverage is pattern-based; Roman Urdu and mixed spellings are incomplete. Results are indicators, not proof that content or a sender is fraudulent.

## Run

From `ai-service/`:

```powershell
python -m unittest discover -s tests
```

Run the integrated service from the same directory:

```powershell
uvicorn main:app --host 127.0.0.1 --port 8000
```
