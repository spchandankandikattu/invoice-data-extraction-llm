# Invoice Data Extraction with LLMs (Indian GST invoices)

Turning invoices into validated, structured data with Gemini - built from my experience in audit and billing, where
reading invoice values by hand is slow and error-prone.

**Tools:** Python, Google Gemini API, Pydantic, pypdf, pytest

## The problem
An LLM can read an invoice, but in finance "mostly right" isn't good enough. So every extraction is checked against
rules an accountant would use, and the prompt versions are measured field by field.

## Prompt versions
| Version | Idea |
|---|---|
| v1 | "extract the invoice details as JSON" |
| v2 | exact JSON schema + rules (Indian date format, number format, seller vs buyer, CGST/SGST/IGST mapping, OCR noise) |
| v3 | v2 + **validate-and-repair**: if the output fails validation, the errors are sent back to the model once to fix |

## Validation (`src/schema.py`)
- Pydantic schema with types and GSTIN format check (15 characters, state code + PAN pattern)
- Line items add up to the subtotal; quantity x rate = amount
- Subtotal + taxes = total
- CGST = SGST; intra-state invoices use CGST+SGST, inter-state use IGST (based on the GSTIN state codes)

## Test set
Real invoices can't be published, so `generate_invoices.py` creates 60 labelled invoices: 3 layouts (table, list,
single paragraph), different date formats, intra/inter-state tax, and OCR-style noise on ~35% of them.
The test set is in `data/invoices/` (text + correct JSON for each).

## Results
<!-- paste the main tables / charts from your run here (reports/figures has the saved charts) -->

## Run
```bash
pip install -r requirements.txt
export GEMINI_API_KEY=...
python evaluate.py                         # all three versions
python extract_file.py my_invoice.pdf      # one real (text) PDF
python evaluate.py --provider mock         # pipeline check without a key
pytest -q
```

## Author

**S P Chandan Kandikattu** - [LinkedIn](https://www.linkedin.com/in/<your-profile>)
