"""ScamShield FastAPI inference and preprocessing API."""
import hmac
import os
from typing import Literal, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.preprocessing import DEFAULT_MAX_CHARS, PREPROCESS_VERSION, preprocess_text
from app.ocr import OcrOptions, error_to_analysis_result, process_screenshot, to_analysis_result
from app.ocr.errors import OcrError, OcrInputError
from app.ocr.router import create_router as create_ocr_router
from detectors import analyze_phone, analyze_screenshot_text, analyze_text, analyze_url

app = FastAPI(title="ScamShield AI inference", version="0.3.0")
INTERNAL_KEY = os.getenv("AI_INTERNAL_KEY", "")
MAX_IMAGE_BYTES = int(os.getenv("SCAN_MAX_IMAGE_MB", "5")) * 1024 * 1024
PREPROCESS_MAX_CHARS = int(os.getenv("PREPROCESS_MAX_CHARS", DEFAULT_MAX_CHARS))
PREPROCESS_MAX_BATCH = int(os.getenv("PREPROCESS_MAX_BATCH", "100"))


def require_internal_key(x_internal_key: Optional[str] = Header(default=None)) -> None:
    if INTERNAL_KEY and not hmac.compare_digest(x_internal_key or "", INTERNAL_KEY):
        raise HTTPException(status_code=401, detail="unauthorized")


# Full OCR report endpoint for trusted internal consumers; screenshot scans also
# use the same service through /analyze/image below.
app.include_router(create_ocr_router(dependencies=[Depends(require_internal_key)]))


class AnalysisResult(BaseModel):
    verdict: Literal["safe", "suspicious", "scam", "unknown"]
    risk_score: Optional[int] = Field(default=None, ge=0, le=100, description="Estimated risk; null means evidence is insufficient.")
    confidence: float = Field(ge=0, le=1, description="Evidence coverage, not probability of a scam.")
    language: Optional[str] = None
    reasons: list[str] = []
    signals: dict = {}


class TextIn(BaseModel):
    scan_id: str
    text: str = Field(min_length=1, max_length=20000)


class UrlIn(BaseModel):
    scan_id: str
    url: str
    original: Optional[str] = None
    hostname: str
    scheme_assumed: bool = False
    has_credentials: bool = False
    is_punycode: bool = False
    is_ip_host: bool = False


class PhoneIn(BaseModel):
    scan_id: str
    phone: str
    kind: str
    e164: Optional[str] = None
    country: Optional[str] = None
    is_valid: Optional[bool] = None
    context: str = Field(default="", max_length=4000)


class PreprocessIn(BaseModel):
    text: str = ""
    source: Literal["text", "ocr"] = "text"
    redact_sensitive: bool = True
    include_token_tags: bool = False


class PreprocessBatchIn(BaseModel):
    texts: list[str]
    source: Literal["text", "ocr"] = "text"
    redact_sensitive: bool = True


@app.get("/health")
def health():
    return {"status": "ok", "stub": False, "preprocessing": PREPROCESS_VERSION}


@app.post("/v1/preprocess", dependencies=[Depends(require_internal_key)])
def preprocess(body: PreprocessIn):
    return preprocess_text(body.text, source=body.source, redact_sensitive=body.redact_sensitive,
                           include_token_tags=body.include_token_tags, max_chars=PREPROCESS_MAX_CHARS)


@app.post("/v1/preprocess/batch", dependencies=[Depends(require_internal_key)])
def preprocess_batch(body: PreprocessBatchIn):
    if len(body.texts) > PREPROCESS_MAX_BATCH:
        raise HTTPException(status_code=413, detail=f"At most {PREPROCESS_MAX_BATCH} texts per request.")
    return {"results": [preprocess_text(text, source=body.source, redact_sensitive=body.redact_sensitive,
                                         max_chars=PREPROCESS_MAX_CHARS) for text in body.texts]}


@app.post("/v1/language", dependencies=[Depends(require_internal_key)])
def identify_message_language(body: PreprocessIn):
    return preprocess_text(body.text, source=body.source, redact_sensitive=body.redact_sensitive,
                           include_token_tags=body.include_token_tags, max_chars=PREPROCESS_MAX_CHARS)["language"]


@app.post("/analyze/text", response_model=AnalysisResult, dependencies=[Depends(require_internal_key)])
def analyze_text_route(body: TextIn):
    return analyze_text(body.text)


@app.post("/analyze/url", response_model=AnalysisResult, dependencies=[Depends(require_internal_key)])
def analyze_url_route(body: UrlIn):
    return analyze_url(body.url, {"has_credentials": body.has_credentials,
                                  "is_punycode": body.is_punycode, "is_ip_host": body.is_ip_host})


@app.post("/analyze/phone", response_model=AnalysisResult, dependencies=[Depends(require_internal_key)])
def analyze_phone_route(body: PhoneIn):
    return analyze_phone(body.phone, body.context, {"country": body.country, "kind": body.kind,
                                                    "is_valid": body.is_valid})


@app.post("/analyze/image", response_model=AnalysisResult, dependencies=[Depends(require_internal_key)])
def analyze_image(scan_id: str = Form(...), file: UploadFile = File(...)):
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image too large")
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="unsupported image type")
    try:
        # Module 4 validates, enhances and reads the screenshot. The detector applies
        # Module 3 through analyze_text, so avoid normalizing the same OCR text twice.
        ocr = process_screenshot(data, OcrOptions(preprocess=False))
        return AnalysisResult(**to_analysis_result(ocr, analyze_screenshot_text))
    except OcrInputError as exc:
        # User-correctable image problems are scan results, never a safe verdict.
        return AnalysisResult(**error_to_analysis_result(exc))
    except OcrError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.public_message) from exc
