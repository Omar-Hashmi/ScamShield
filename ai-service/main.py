"""ScamShield FastAPI inference and preprocessing API."""
import hmac
import io
import os
from typing import Literal, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.preprocessing import DEFAULT_MAX_CHARS, PREPROCESS_VERSION, preprocess_text
from detectors import analyze_phone, analyze_screenshot_text, analyze_text, analyze_url

app = FastAPI(title="ScamShield AI inference", version="0.3.0")
INTERNAL_KEY = os.getenv("AI_INTERNAL_KEY", "")
MAX_IMAGE_BYTES = int(os.getenv("SCAN_MAX_IMAGE_MB", "5")) * 1024 * 1024
PREPROCESS_MAX_CHARS = int(os.getenv("PREPROCESS_MAX_CHARS", DEFAULT_MAX_CHARS))
PREPROCESS_MAX_BATCH = int(os.getenv("PREPROCESS_MAX_BATCH", "100"))


def require_internal_key(x_internal_key: Optional[str] = Header(default=None)) -> None:
    if INTERNAL_KEY and not hmac.compare_digest(x_internal_key or "", INTERNAL_KEY):
        raise HTTPException(status_code=401, detail="unauthorized")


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
async def analyze_image(scan_id: str = Form(...), file: UploadFile = File(...)):
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image too large")
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="unsupported image type")
    try:
        from PIL import Image
        import pytesseract
        from pytesseract import Output

        image = Image.open(io.BytesIO(data)).convert("RGB")
        try:
            ocr = pytesseract.image_to_data(image, lang="eng", output_type=Output.DICT)
        except pytesseract.TesseractNotFoundError:
            return AnalysisResult(verdict="unknown", risk_score=None, confidence=0,
                                  reasons=["The Tesseract OCR engine is not installed or is not on PATH. Install it to analyze screenshot text."],
                                  signals={"method": "screenshot_ocr", "ocr_available": False})
        words, scores = [], []
        for word, raw_score in zip(ocr.get("text", []), ocr.get("conf", [])):
            if word and word.strip():
                words.append(word.strip())
                try:
                    if float(raw_score) >= 0:
                        scores.append(float(raw_score) / 100)
                except (TypeError, ValueError):
                    pass
        extracted = " ".join(words)
        ocr_confidence = sum(scores) / len(scores) if scores else 0.0
        result = analyze_screenshot_text(extracted, ocr_confidence)
        return AnalysisResult(**result)
    except ImportError:
        return AnalysisResult(verdict="unknown", risk_score=None, confidence=0,
                              reasons=["Screenshot OCR is not installed. Install Pillow, pytesseract, and the Tesseract OCR engine to analyze image text."],
                              signals={"method": "screenshot_ocr", "ocr_available": False})
    except Exception:
        return AnalysisResult(verdict="unknown", risk_score=None, confidence=0,
                              reasons=["The screenshot could not be read by OCR. Try a clearer image or paste the message text."],
                              signals={"method": "screenshot_ocr", "ocr_available": True})
