"""Quick CLI:  python -m app.preprocessing "Aapka account block ho gaya hai"  [--ocr] [--tags]"""
import json
import sys

from .pipeline import preprocess_text

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    text = " ".join(args) if args else sys.stdin.read()
    out = preprocess_text(text, source="ocr" if "--ocr" in sys.argv else "text", include_token_tags="--tags" in sys.argv)
    print(json.dumps(out, ensure_ascii=False, indent=2))
