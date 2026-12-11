"""Field-level accuracy of each prompt version on the labelled invoices.

    python generate_invoices.py --n 60
    python evaluate.py                    # Gemini
    python evaluate.py --provider mock    # pipeline test, no key
"""
import argparse
import json
import random
from pathlib import Path

import pandas as pd

from src.extract import extract
from src.llm import LLM

FIELDS = ["invoice_number", "invoice_date", "seller_name", "seller_gstin", "buyer_name", "buyer_gstin",
          "subtotal", "cgst", "sgst", "igst", "total"]


def norm(v):
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    if v is None:
        return None
    try:
        return round(float(str(v).replace(",", "")), 2)
    except ValueError:
        return " ".join(str(v).upper().split())


def score(pred, truth):
    out = {f: norm(pred.get(f)) == norm(truth.get(f)) for f in FIELDS}
    p_items = {(norm(i.get("description")), norm(i.get("amount"))) for i in pred.get("line_items", []) or [] if isinstance(i, dict)}
    t_items = {(norm(i["description"]), norm(i["amount"])) for i in truth["line_items"]}
    out["line_items"] = p_items == t_items
    return out


def make_mock(truths):
    """Returns ground truth with some realistic mistakes; the repair step fixes them if the errors are sent back."""
    def fn(prompt, json_mode=False, **_):
        name = next(t for t in truths if truths[t]["invoice_number"] in prompt)
        ans = json.loads(json.dumps(truths[name]))
        rnd = random.Random(len(prompt))
        if "previous answer" not in prompt and rnd.random() < 0.4:
            ans["total"] = round(ans["total"] * 1.1, 2)            # a misread total
        if "Return JSON with exactly" not in prompt:                 # v1: no schema, so field names drift
            ans["gst_total"] = ans.pop("cgst") + ans.pop("sgst")
            ans["date"] = ans.pop("invoice_date")
        return json.dumps(ans)
    return fn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="gemini", choices=["gemini", "mock"])
    ap.add_argument("--data", default="data/invoices")
    ap.add_argument("--versions", default="v1,v2,v3")
    a = ap.parse_args()

    files = sorted(Path(a.data).glob("*.txt"))
    truths = {f.stem: json.loads(f.with_suffix(".json").read_text()) for f in files}
    llm = LLM(a.provider, mock_fn=make_mock(truths))

    rows = []
    for v in a.versions.split(","):
        for f in files:
            r = extract(llm, f.read_text(), version=v)
            s = score(r["data"], truths[f.stem])
            rows.append({"version": v, "file": f.name, **s, "all_correct": all(s.values()),
                         "passed_validation": not r["errors"], "calls": r["calls"], "repaired": r["repaired"]})
        print(f"{v} done")

    df = pd.DataFrame(rows)
    Path("results").mkdir(exist_ok=True)
    df.to_csv("results/per_invoice.csv", index=False)
    summary = df.groupby("version")[FIELDS + ["line_items", "all_correct", "passed_validation", "repaired", "calls"]].mean().round(3).T
    summary.to_csv("results/summary.csv")
    print(summary.to_markdown())


if __name__ == "__main__":
    main()
