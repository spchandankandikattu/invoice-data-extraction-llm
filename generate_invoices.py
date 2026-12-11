"""Creates a labelled test set of Indian GST invoices as plain text, with the correct answer for each one.

Real invoices can't be shared publicly, so the evaluation set is generated. To make it harder than a clean
template, the invoices use 3 different layouts, different date formats, intra-state (CGST+SGST) and inter-state
(IGST) tax, and some get "OCR noise" (broken spacing, O/0 swaps in labels, missing line breaks).

    python generate_invoices.py --n 60
"""
import argparse
import json
import random
import string
from datetime import date, timedelta
from pathlib import Path

SELLERS = [("Sri Lakshmi Textiles", "37"), ("Godavari Traders", "37"), ("Deccan Office Supplies", "36"),
           ("Pune Packaging Pvt Ltd", "27"), ("Coromandel Electricals", "33"), ("Krishna Agro Foods", "37")]
BUYERS = [("Twin City Retail LLP", "36"), ("Eluru Hardware Mart", "37"), ("Vizag Fabrics", "37"),
          ("Hyderabad Hotels Pvt Ltd", "36"), ("Chennai Garments Co", "33"), ("Nashik Distributors", "27")]
ITEMS = [("Cotton fabric (per metre)", 180, 5), ("A4 paper ream 75gsm", 260, 12), ("LED tube light 20W", 310, 12),
         ("Corrugated box 18x12x12", 42, 12), ("Copper wire 1.5 sq mm (90m)", 1650, 18), ("Basmati rice 25kg bag", 1890, 5),
         ("Office chair - mesh back", 4200, 18), ("Packing tape 2 inch", 65, 18), ("Polyester thread spool", 38, 12)]


def gstin(state):
    pan = "".join(random.choices(string.ascii_uppercase, k=5)) + "".join(random.choices(string.digits, k=4)) + random.choice(string.ascii_uppercase)
    return f"{state}{pan}1Z{random.choice(string.digits + string.ascii_uppercase)}"


def make_one(i):
    seller, s_state = random.choice(SELLERS)
    buyer, b_state = random.choice(BUYERS)
    inter = s_state != b_state
    d = date(2025, 4, 1) + timedelta(days=random.randint(0, 600))
    inv_no = random.choice([f"INV/{d.year}-{str(d.year + 1)[2:]}/{random.randint(1, 999):04d}", f"{random.randint(1000, 9999)}",
                            f"GT-{random.randint(100, 999)}/{d.month:02d}"])
    items, sub = [], 0.0
    tax_rates = set()
    for name, price, rate in random.sample(ITEMS, random.randint(1, 4)):
        qty = random.randint(1, 40)
        amt = round(qty * price, 2)
        items.append({"description": name, "quantity": qty, "unit_price": float(price), "amount": amt, "gst_rate": rate})
        sub += amt; tax_rates.add(rate)
    tax = round(sum(it["amount"] * it["gst_rate"] / 100 for it in items), 2)
    cgst = sgst = igst = 0.0
    if inter:
        igst = tax
    else:
        cgst = sgst = round(tax / 2, 2)
    total = round(sub + cgst + sgst + igst, 2)
    truth = {"invoice_number": inv_no, "invoice_date": d.isoformat(), "seller_name": seller, "seller_gstin": gstin(s_state),
             "buyer_name": buyer, "buyer_gstin": gstin(b_state),
             "line_items": [{k: v for k, v in it.items() if k != "gst_rate"} for it in items],
             "subtotal": round(sub, 2), "cgst": cgst, "sgst": sgst, "igst": igst, "total": total}
    text = random.choice([layout_a, layout_b, layout_c])(truth, items, d)
    if random.random() < 0.35:
        text = ocr_noise(text)
    return text, truth


def money(x):
    return f"{x:,.2f}"


def layout_a(t, items, d):
    lines = [t["seller_name"].upper(), f"GSTIN: {t['seller_gstin']}", "TAX INVOICE", "",
             f"Invoice No: {t['invoice_number']}        Date: {d.strftime('%d/%m/%Y')}", "",
             f"Bill To: {t['buyer_name']}", f"GSTIN: {t['buyer_gstin']}", "",
             f"{'Description':35s}{'Qty':>6s}{'Rate':>10s}{'GST%':>6s}{'Amount':>14s}"]
    for it in items:
        lines.append(f"{it['description']:35s}{it['quantity']:>6d}{it['unit_price']:>10.2f}{it['gst_rate']:>6d}{money(it['amount']):>14s}")
    lines += ["", f"Taxable Value: {money(t['subtotal'])}"]
    lines += [f"IGST: {money(t['igst'])}"] if t["igst"] else [f"CGST: {money(t['cgst'])}", f"SGST: {money(t['sgst'])}"]
    lines += [f"Grand Total: Rs. {money(t['total'])}", "", "Thank you for your business"]
    return "\n".join(lines)


def layout_b(t, items, d):
    lines = [f"From: {t['seller_name']} (GSTIN {t['seller_gstin']})", f"To: {t['buyer_name']} | GSTIN {t['buyer_gstin']}",
             f"Bill # {t['invoice_number']} dated {d.strftime('%d %b %Y')}", "-" * 60]
    for n, it in enumerate(items, 1):
        lines.append(f"{n}. {it['description']} - {it['quantity']} x {it['unit_price']:.2f} = {money(it['amount'])}  (GST {it['gst_rate']}%)")
    lines += ["-" * 60, f"Sub Total ........ {money(t['subtotal'])}"]
    if t["igst"]:
        lines.append(f"Integrated GST ... {money(t['igst'])}")
    else:
        lines += [f"Central GST ...... {money(t['cgst'])}", f"State GST ........ {money(t['sgst'])}"]
    lines.append(f"AMOUNT PAYABLE ... INR {money(t['total'])}")
    return "\n".join(lines)


def layout_c(t, items, d):
    head = (f"{t['seller_name']}, GST No. {t['seller_gstin']}. Invoice {t['invoice_number']}, issued on {d.strftime('%Y-%m-%d')} "
            f"to {t['buyer_name']} (GST No. {t['buyer_gstin']}).")
    body = " ".join(f"{it['description']}: qty {it['quantity']} @ {it['unit_price']:.2f}, value {money(it['amount'])};" for it in items)
    tax = f"IGST {money(t['igst'])}" if t["igst"] else f"CGST {money(t['cgst'])} and SGST {money(t['sgst'])}"
    return f"{head}\nItems - {body}\nTaxable amount {money(t['subtotal'])}, {tax}. Total due {money(t['total'])}."


def ocr_noise(text):
    text = text.replace("Invoice", random.choice(["Inv0ice", "Invoice", "lnvoice"])).replace("Total", random.choice(["Tota1", "Total", "TOTAL"]))
    if random.random() < 0.5:
        text = text.replace("\n\n", "\n")
    return "".join(c + (" " if c == ":" and random.random() < 0.3 else "") for c in text)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--out", default="data/invoices")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    random.seed(a.seed)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for i in range(a.n):
        text, truth = make_one(i)
        (out / f"invoice_{i:03d}.txt").write_text(text)
        (out / f"invoice_{i:03d}.json").write_text(json.dumps(truth, indent=2))
    print(f"wrote {a.n} invoices to {out}")
