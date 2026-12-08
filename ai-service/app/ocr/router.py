"""HTTP layer for Module 4.

All behaviour lives in `handle_ocr_request()` - a plain function that is unit-tested without any web
framework. `create_router()` only adapts it to FastAPI, so mounting Module 4 into the existing
AI service is two lines (see CONNECT.md):

    from app.ocr.router import create_router
    app.include_router(create_router(dependencies=[Depends(require_internal_key)]))

NOTE: no `from __future__ import annotations` here on purpose - FastAPI resolves parameter types at runtime.
"""
import logging
from typing import Any, Dict, Optional, Sequence, Tuple

from .errors import OcrBusyError, OcrError
from .service import OcrService, get_service, ocr_health
from .types import OcrOptions

log = logging.getLogger("scamshield.ocr")

try:
    from fastapi import APIRouter, File, Form, UploadFile
    from fastapi.responses import JSONResponse
    HAS_FASTAPI = True
except ImportError:  # pragma: no cover - lets the package be imported (and tested) without FastAPI
    HAS_FASTAPI = False


def parse_bool(value: Any, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def handle_ocr_request(data: bytes, params: Optional[Dict[str, Any]] = None,
                       service: Optional[OcrService] = None) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
    """Run OCR and return (http_status, json_body, extra_headers). Never raises, never echoes content."""
    params = params or {}
    try:
        svc = service or get_service()
        strip = params.get("strip_ui")
        opts = OcrOptions(
            languages=str(params.get("languages") or "auto")[:40],
            preprocess=parse_bool(params.get("preprocess"), True),
            redact_sensitive=parse_bool(params.get("redact_sensitive"), True),
            include_text=parse_bool(params.get("include_text"), True),
            strip_ui_chrome=None if strip in (None, "") else parse_bool(strip, True),
        )
        result = svc.process(data, opts)
        return 200, result.to_dict(include_text=opts.include_text), {}
    except OcrBusyError as exc:
        return exc.http_status, {"message": exc.public_message, "code": exc.code}, {"Retry-After": "3"}
    except OcrError as exc:
        return exc.http_status, {"message": exc.public_message, "code": exc.code}, {}
    except Exception:  # noqa: BLE001 - last line of defence: log details server-side, send nothing revealing
        log.exception("unexpected OCR failure")
        return 500, {"message": "The screenshot could not be processed.", "code": "internal_error"}, {}


def create_router(dependencies: Optional[Sequence[Any]] = None, service: Optional[OcrService] = None):
    if not HAS_FASTAPI:
        raise RuntimeError("FastAPI and python-multipart are required: pip install fastapi python-multipart")

    router = APIRouter(dependencies=list(dependencies or []), tags=["module-4-ocr"])

    @router.post("/v1/ocr")
    def ocr_endpoint(
        file: UploadFile = File(...),
        languages: str = Form("auto"),
        preprocess: str = Form("true"),
        redact_sensitive: str = Form("true"),
        include_text: str = Form("true"),
        strip_ui: Optional[str] = Form(None),
    ):
        # sync endpoint -> FastAPI runs it in a worker thread, so Tesseract never blocks the event loop
        svc = service or get_service()
        data = file.file.read(svc.limits.max_image_bytes + 1)      # read at most limit+1 bytes
        status, body, headers = handle_ocr_request(
            data, {"languages": languages, "preprocess": preprocess, "redact_sensitive": redact_sensitive,
                   "include_text": include_text, "strip_ui": strip_ui}, svc)
        return JSONResponse(body, status_code=status, headers=headers)

    @router.get("/v1/ocr/health")
    def ocr_health_endpoint():
        return ocr_health()

    return router
