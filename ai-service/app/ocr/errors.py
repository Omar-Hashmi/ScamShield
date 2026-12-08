"""Typed errors. `public_message` is always safe to show to end users (never echoes content)."""
from __future__ import annotations


class OcrError(Exception):
    code = "ocr_error"
    http_status = 500
    public_message = "The screenshot could not be processed."

    def __init__(self, public_message: str | None = None, *, code: str | None = None, http_status: int | None = None):
        super().__init__(public_message or self.public_message)
        if public_message:
            self.public_message = public_message
        if code:
            self.code = code
        if http_status:
            self.http_status = http_status


class OcrInputError(OcrError):
    """The caller sent something we refuse to process (bad type, too large, damaged...)."""
    code = "invalid_image"
    http_status = 422
    public_message = "That file is not a readable image."


class OcrBusyError(OcrError):
    code = "busy"
    http_status = 503
    public_message = "The OCR service is busy. Please try again in a moment."


class OcrTimeoutError(OcrError):
    code = "timeout"
    http_status = 504
    public_message = "Reading the screenshot took too long. Try a smaller or clearer image."


class OcrEngineError(OcrError):
    """The OCR engine crashed or returned garbage. Details stay in the server log only."""
    code = "engine_error"
    http_status = 502
    public_message = "The OCR engine failed to read this screenshot."
