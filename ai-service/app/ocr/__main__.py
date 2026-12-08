"""CLI:  python -m app.ocr screenshot.png [--lang auto|eng|urd+eng] [--json] [--no-module3]"""
import json
import sys

from .errors import OcrError
from .service import process_screenshot
from .types import OcrOptions


def main(argv: list) -> int:
    paths = [a for a in argv if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    lang = "auto"
    if "--lang" in argv:
        lang = argv[argv.index("--lang") + 1]
        paths = [p for p in paths if p != lang]
    try:
        data = open(paths[0], "rb").read()
        result = process_screenshot(data, OcrOptions(languages=lang, preprocess="--no-module3" not in argv))
    except OcrError as exc:
        print(f"error [{exc.code}]: {exc.public_message}")
        return 1
    except OSError as exc:
        print(f"cannot read file: {exc}")
        return 1
    if "--json" in argv:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0
    print(f"status={result.status}  confidence={result.confidence:.2f}  quality={result.quality.get('level')}  "
          f"languages={result.languages_used}  script={result.script}  total={result.timing_ms.get('total')}ms")
    for issue in result.quality.get("issues", []):
        print(f"  ! {issue}")
    print("-" * 60)
    print(result.clean_text or "(no text found)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
