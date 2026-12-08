"""ScamShield AI - Module 4: OCR & Screenshot Processing.

    from app.ocr import process_screenshot
    result = process_screenshot(image_bytes)          # -> OcrResult
    text, ocr_confidence = result.for_detection()     # -> Module 5: analyze_screenshot_text(text, ocr_confidence)
"""
from .adapters import error_to_analysis_result, to_analysis_result  # noqa: F401
from .config import OcrLimits  # noqa: F401
from .errors import (  # noqa: F401
    OcrBusyError, OcrEngineError, OcrError, OcrInputError, OcrTimeoutError,
)
from .service import OcrService, get_service, ocr_health, process_screenshot  # noqa: F401
from .types import OCR_VERSION, OcrOptions, OcrResult  # noqa: F401
