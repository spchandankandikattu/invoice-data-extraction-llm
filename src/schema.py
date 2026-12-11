import re
from datetime import date
from typing import List

from pydantic import BaseModel, field_validator

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


class LineItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    amount: float


class Invoice(BaseModel):
    invoice_number: str
    invoice_date: date
    seller_name: str
    seller_gstin: str
    buyer_name: str
    buyer_gstin: str
    line_items: List[LineItem]
    subtotal: float
    cgst: float = 0.0
    sgst: float = 0.0
    igst: float = 0.0
    total: float

    @field_validator("seller_gstin", "buyer_gstin")
    @classmethod
    def gstin_format(cls, v):
        v = v.strip().upper().replace(" ", "")
        if not GSTIN_RE.match(v):
            raise ValueError(f"'{v}' is not a valid 15-character GSTIN")
        return v


def business_checks(inv: Invoice, tol=1.0):
    """Accounting rules the numbers must follow. Returns a list of problems (empty = OK)."""
    problems = []
    items_sum = sum(i.amount for i in inv.line_items)
    if abs(items_sum - inv.subtotal) > tol:
        problems.append(f"line items add up to {items_sum:.2f} but subtotal is {inv.subtotal:.2f}")
    for i in inv.line_items:
        if abs(i.quantity * i.unit_price - i.amount) > tol:
            problems.append(f"'{i.description}': {i.quantity} x {i.unit_price} != {i.amount}")
    if abs(inv.subtotal + inv.cgst + inv.sgst + inv.igst - inv.total) > tol:
        problems.append("subtotal + taxes does not equal total")
    if inv.igst and (inv.cgst or inv.sgst):
        problems.append("IGST and CGST/SGST should not both be present")
    if abs(inv.cgst - inv.sgst) > tol:
        problems.append("CGST and SGST should be equal")
    same_state = inv.seller_gstin[:2] == inv.buyer_gstin[:2]
    if same_state and inv.igst:
        problems.append("seller and buyer are in the same state, expected CGST+SGST not IGST")
    if not same_state and (inv.cgst or inv.sgst):
        problems.append("seller and buyer are in different states, expected IGST")
    return problems
