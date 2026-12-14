"""Plain-code checks on what Claude read. The AI reads; the rules decide."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .models import Invoice

TOL = 0.02          # money tolerance
PRICE_TOL = 0.005   # 0.5% over the PO price is allowed (rounding)


def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower().replace("&", "and")).strip()


def words(s: str) -> set[str]:
    return {w for w in norm(s).split() if len(w) > 1}


@dataclass
class Flag:
    code: str
    message: str


@dataclass
class CheckResult:
    supplier_id: str | None
    flags: list[Flag] = field(default_factory=list)
    due_by_terms: str | None = None
    po_lines_matched: int = 0


class Books:
    """Suppliers, purchase orders and the ledger of invoices already approved."""

    def __init__(self, data_dir: str | Path, extra_ledgers: list[Path] | None = None):
        d = Path(data_dir)
        with open(d / "suppliers.csv", newline="", encoding="utf-8") as f:
            self.suppliers = list(csv.DictReader(f))
        with open(d / "purchase_orders.csv", newline="", encoding="utf-8") as f:
            self.po_lines = list(csv.DictReader(f))
        self.seen: set[tuple[str, str]] = set()
        for ledger in [d / "ledger.csv", *(extra_ledgers or [])]:
            if ledger.exists():
                with open(ledger, newline="", encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        self.seen.add((r["supplier_id"], norm(r["invoice_number"])))

    def find_supplier(self, name: str) -> dict | None:
        n = norm(name)
        for s in self.suppliers:
            names = [s["name"]] + [a for a in s["aliases"].split(";") if a]
            if any(norm(x) == n for x in names):
                return s
        best, score = None, 0.0
        for s in self.suppliers:  # loose match, e.g. "PACBAG PACKAGING CO"
            a, b = words(s["name"]), words(name)
            j = len(a & b) / max(1, len(a | b))
            if j > score:
                best, score = s, j
        return best if score >= 0.6 else None

    def po(self, po_number: str) -> list[dict]:
        return [r for r in self.po_lines if norm(r["po_number"]) == norm(po_number)]


def check(inv: Invoice, books: Books, batch_seen: set[tuple[str, str]] | None = None) -> CheckResult:
    flags: list[Flag] = []
    sup = books.find_supplier(inv.supplier_name)
    res = CheckResult(supplier_id=sup["supplier_id"] if sup else None)

    if sup is None:
        flags.append(Flag("unknown_supplier", f"'{inv.supplier_name}' is not an approved supplier."))
    elif sup["approved"].lower() != "yes":
        flags.append(Flag("supplier_not_approved", f"{sup['name']} is not approved for payment."))

    # duplicate: already approved before, or twice in this batch
    key = (res.supplier_id or norm(inv.supplier_name), norm(inv.invoice_number))
    if key in books.seen:
        flags.append(Flag("duplicate", f"Invoice {inv.invoice_number} was already approved before."))
    elif batch_seen is not None and key in batch_seen:
        flags.append(Flag("duplicate", f"Invoice {inv.invoice_number} appears more than once in this batch. Approve only one copy."))

    # maths
    for ln in inv.lines:
        if abs(round(ln.quantity * ln.unit_price, 2) - ln.amount) > TOL:
            flags.append(Flag("math_error", f"Line '{ln.description}': {ln.quantity:g} x {ln.unit_price} is not {ln.amount:.2f}."))
    line_sum = round(sum(ln.amount for ln in inv.lines), 2)
    if inv.subtotal is not None and abs(line_sum - inv.subtotal) > TOL:
        flags.append(Flag("math_error", f"Lines add up to {line_sum:.2f}, but the subtotal says {inv.subtotal:.2f}."))
    base = inv.subtotal if inv.subtotal is not None else line_sum
    expected_total = round(base + (inv.tax or 0) + (inv.shipping or 0), 2)
    if abs(expected_total - inv.total) > TOL:
        flags.append(Flag("math_error", f"Subtotal + tax + shipping = {expected_total:.2f}, but the total says {inv.total:.2f}."))

    if sup is not None:
        if inv.currency.upper() != sup["currency"].upper():
            flags.append(Flag("currency_mismatch", f"Billed in {inv.currency}, but {sup['name']} bills in {sup['currency']}."))
        if inv.invoice_date:
            try:
                res.due_by_terms = (date.fromisoformat(inv.invoice_date) + timedelta(days=int(sup["payment_terms_days"]))).isoformat()
            except ValueError:
                flags.append(Flag("bad_date", f"Invoice date '{inv.invoice_date}' is not a valid date."))

        # purchase order
        if inv.po_number:
            po = books.po(inv.po_number)
            if not po:
                flags.append(Flag("po_not_found", f"PO {inv.po_number} doesn't exist in our purchase orders."))
            elif po[0]["supplier_id"] != sup["supplier_id"]:
                flags.append(Flag("po_wrong_supplier", f"PO {inv.po_number} belongs to another supplier."))
            else:
                for ln in inv.lines:
                    match = max(po, key=lambda r: len(words(r["item"]) & words(ln.description)))
                    if len(words(match["item"]) & words(ln.description)) < 2:
                        flags.append(Flag("not_on_po", f"'{ln.description}' is not on PO {inv.po_number}."))
                        continue
                    res.po_lines_matched += 1
                    if ln.quantity > float(match["qty"]) + 1e-9:
                        flags.append(Flag("qty_over_po", f"'{ln.description}': billed {ln.quantity:g}, PO ordered {float(match['qty']):g}."))
                    if ln.unit_price > float(match["unit_price"]) * (1 + PRICE_TOL):
                        flags.append(Flag("price_over_po", f"'{ln.description}': billed {ln.unit_price} each, PO price {match['unit_price']}."))
        elif sup["po_required"].lower() == "yes":
            flags.append(Flag("missing_po", f"{sup['name']} invoices need a PO number, none printed."))

    if inv.unreadable:
        flags.append(Flag("hard_to_read", "Check by eye: " + ", ".join(inv.unreadable)))
    res.flags = flags
    return res
