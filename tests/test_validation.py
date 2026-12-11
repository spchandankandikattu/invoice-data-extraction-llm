import json
import random

import generate_invoices as g
from evaluate import score
from src.extract import validate


def sample_truth():
    random.seed(1)
    return g.make_one(0)[1]


def test_generated_invoice_passes_all_checks():
    random.seed(3)
    for i in range(30):
        _, truth = g.make_one(i)
        inv, errors = validate(truth)
        assert inv is not None and errors == [], errors


def test_wrong_total_is_caught():
    t = sample_truth()
    t["total"] += 500
    _, errors = validate(t)
    assert any("total" in e for e in errors)


def test_bad_gstin_is_caught():
    t = sample_truth()
    t["seller_gstin"] = "12345"
    inv, errors = validate(t)
    assert inv is None and any("GSTIN" in e for e in errors)


def test_score_ignores_formatting():
    t = sample_truth()
    p = json.loads(json.dumps(t))
    p["subtotal"] = f"{t['subtotal']:,.2f}"
    p["seller_name"] = t["seller_name"].lower()
    assert all(score(p, t).values())
