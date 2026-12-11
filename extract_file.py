"""Extract one invoice (txt or text-based PDF) and print the JSON.

    python extract_file.py path/to/invoice.pdf
"""
import json
import sys
from pathlib import Path

from src.extract import extract
from src.llm import LLM


def read_text(path):
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(p).pages)
    return p.read_text()


if __name__ == "__main__":
    text = read_text(sys.argv[1])
    if not text.strip():
        sys.exit("No text found - the PDF is probably a scanned image and needs OCR first (e.g. pytesseract).")
    result = extract(LLM("gemini"), text, version="v3")
    print(json.dumps(result["data"], indent=2))
    if result["errors"]:
        print("\nNeeds manual review:", *result["errors"], sep="\n- ")
