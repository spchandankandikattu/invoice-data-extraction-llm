"""Three prompt versions for invoice extraction.

v1  - plain instruction, "return JSON"
v2  - explicit schema, field-by-field rules, Indian invoice conventions
v3  - v2 + validate-and-repair: the output is checked with pydantic and the accounting rules; if anything fails,
      the errors are sent back to the model once to fix
"""
import json

from pydantic import ValidationError

from .llm import parse_json
from .schema import Invoice, business_checks

SCHEMA = """{
  "invoice_number": "string, exactly as printed",
  "invoice_date": "YYYY-MM-DD",
  "seller_name": "string", "seller_gstin": "15 characters",
  "buyer_name": "string", "buyer_gstin": "15 characters",
  "line_items": [{"description": "string", "quantity": number, "unit_price": number, "amount": number}],
  "subtotal": number, "cgst": number, "sgst": number, "igst": number, "total": number
}"""

RULES = """Rules:
- Numbers: plain numbers without commas or currency symbols (1,650.00 -> 1650.0).
- Dates in India are day/month/year (05/03/2025 = 5 March 2025). Output YYYY-MM-DD.
- The seller is the company issuing the invoice ("From", letterhead). The buyer is "Bill To"/"To".
- Taxable value / sub total = subtotal. Central GST = cgst, State GST = sgst, Integrated GST = igst. Use 0 for a tax not shown.
- The scan may have OCR errors in labels (Inv0ice, Tota1). Read through them, but copy IDs and GSTINs exactly.
- Do not calculate values that are not printed, except 0 for missing taxes."""


def prompt_v1(text):
    return f"Extract the invoice details from this text and return them as JSON.\n\n{text}"


def prompt_v2(text):
    return f"You extract data from Indian GST invoices.\n\nReturn JSON with exactly this structure:\n{SCHEMA}\n\n{RULES}\n\nInvoice text:\n\"\"\"\n{text}\n\"\"\""


def repair_prompt(text, previous, errors):
    return (prompt_v2(text) + f"\n\nYour previous answer was:\n{previous}\n\nIt has these problems:\n- "
            + "\n- ".join(errors) + "\n\nRe-read the invoice and return the corrected JSON. Only change what is wrong.")


def validate(obj):
    """Returns (Invoice or None, list of errors)."""
    if obj is None:
        return None, ["output is not valid JSON"]
    try:
        inv = Invoice(**obj)
    except ValidationError as e:
        return None, [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
    return inv, business_checks(inv)


def extract(llm, text, version="v3"):
    """Returns dict(data, errors, calls, repaired)."""
    prompt = prompt_v1(text) if version == "v1" else prompt_v2(text)
    raw = llm.generate(prompt, json_mode=(version != "v1"))["text"]
    obj = parse_json(raw)
    inv, errors = validate(obj)
    calls, repaired = 1, False
    if version == "v3" and errors:
        raw2 = llm.generate(repair_prompt(text, raw, errors), json_mode=True)["text"]
        obj2 = parse_json(raw2)
        inv2, errors2 = validate(obj2)
        calls, repaired = 2, True
        if len(errors2) <= len(errors):
            obj, inv, errors = obj2, inv2, errors2
    data = json.loads(inv.model_dump_json()) if inv else (obj or {})
    return {"data": data, "errors": errors, "calls": calls, "repaired": repaired}
