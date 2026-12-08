# Module 4: OCR and Screenshot Processing

Module 4 extends the existing FastAPI AI service and is used by the established screenshot scan flow. The backend still validates and temporarily stores an upload, sends it to `/analyze/image`, and removes the temporary file after analysis. OCR image bytes and extracted text are not written to MongoDB. The Module 4 package itself operates on image bytes in memory.

## Flow

```text
React screenshot upload
  -> Express /api/scans (signature validation, size limit, temporary file)
  -> FastAPI /analyze/image
  -> Module 4 image validation, enhancement, OCR, cleanup and confidence/quality assessment
  -> Module 5 screenshot detector (which applies Module 3 text preprocessing)
  -> existing scan result shape -> React result card
```

The full OCR report is also available to trusted internal consumers at `POST /v1/ocr` and engine status at `GET /v1/ocr/health`. These routes use the existing `AI_INTERNAL_KEY` dependency. The report includes original and cleaned OCR text when `include_text=true`, validation and quality warnings, languages used, attempts, and processing timings. Use `include_text=false` when only metrics are needed.

The displayed 0–100 value is an evidence-based risk score, not a statistically calibrated probability. Screenshot scores use the OCR text, scam indicators, and link structure; OCR confidence is reported separately. The detector cannot establish who sent a message, whether the recipient requested a code, or whether a job offer is genuine without additional context or external reputation data. Low-evidence cases should be treated cautiously.

## Package layout

- `ai-service/app/ocr/imaging.py`: byte-signature validation, safe decoding, EXIF orientation, transparency flattening, sizing, contrast and image variants.
- `ai-service/app/ocr/engine.py`: direct Tesseract subprocess interface, language discovery and timeout handling.
- `ai-service/app/ocr/service.py`: bounded concurrency, adaptive OCR attempts, cleanup, quality assessment and optional Module 3 handoff.
- `ai-service/app/ocr/cleaning.py` and `quality.py`: conservative text cleanup, line assembly, OCR quality and script reporting.
- `ai-service/app/ocr/adapters.py`: maps OCR metadata into the existing detector result schema.
- `ai-service/app/ocr/router.py`: structured internal API endpoints.
- `ai-service/tests/test_ocr_*.py`: unit and integration coverage.

## Setup

From `ai-service/`, install Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

Install Tesseract separately. On Windows, use the UB Mannheim Tesseract installer and include English (`eng`) and Urdu (`urd`) trained data. Ensure the executable is on `PATH`, or set `TESSERACT_CMD` to its full path. Verify with:

```powershell
tesseract --version
tesseract --list-langs
```

The language list needs `eng`; Urdu OCR requires `urd`. In Debian/Ubuntu environments, use `sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-urd`.

The service honors `SCAN_MAX_IMAGE_MB` (shared with the backend), `TESSERACT_CMD`, `OCR_DEFAULT_LANGUAGES`, `OCR_TIME_BUDGET_S`, `OCR_MAX_ATTEMPTS`, `OCR_MAX_CONCURRENCY`, `OCR_MAX_MEGAPIXELS`, `OCR_QUEUE_WAIT_S`, and `OCR_STRIP_UI`. The default OCR time budget is 24 seconds, below the backend AI request timeout.

## Running and using

Start the AI service from `ai-service/` as usual:

```powershell
uvicorn main:app --host 127.0.0.1 --port 8000
```

The independent CLI accepts an image path and can print JSON:

```powershell
python -m app.ocr path\to\screenshot.png --json
```

The normal user workflow is the existing frontend Screenshot scan, with no additional app or server. For internal API use, send `multipart/form-data` with `file`; optional fields are `languages` (`auto`, `eng`, `urd`, or combinations such as `urd+eng`), `preprocess`, `redact_sensitive`, `include_text`, and `strip_ui`. Include `X-Internal-Key` when `AI_INTERNAL_KEY` is configured.

## Tests

From `ai-service/`, run existing and Module 4 Python tests:

```powershell
python -m unittest discover -s tests
```

The Module 4 unit tests use a scripted OCR engine for deterministic image, cleanup, timeout, routing, and privacy checks. Tests needing a real Tesseract executable skip when it is absent. Cross-module tests exercise Module 3 and the screenshot detector. Backend regressions can be run from the repository root with `node --test backend/test/validators.test.js`.

## Limitations

- Urdu OCR requires Tesseract's separately installed `urd` trained data. Code paths and language discovery are implemented, but real Urdu OCR accuracy must be verified with that data and representative Urdu screenshots; scripted tests do not establish accuracy.
- No labeled ground-truth corpus is included, so no CER/WER accuracy benchmark is claimed. OCR confidence is a Tesseract score, not a calibrated probability.
- OCR remains sensitive to image quality and script/font. Handwriting, angled camera photos, text embedded in stickers, and crowded multi-chat images may not read reliably. Low-confidence results are flagged, and unreadable input is never reported safe.
- The project has no frontend widget that displays the OCR transcript to the end user; the existing screenshot experience returns the scam assessment. Trusted internal callers can use `/v1/ocr` for the structured extraction report.
