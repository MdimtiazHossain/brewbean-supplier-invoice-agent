"""With a perfect reading of each demo invoice, the rules must raise exactly the expected flags."""
import importlib.util
from pathlib import Path

import pytest

from invoice_agent.checks import Books, check, norm
from invoice_agent.models import Invoice, Line

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("make_invoices", ROOT / "tools" / "make_invoices.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)


def perfect_reading(inv) -> Invoice:
    sub, tax, ship, total = gen.totals(inv)
    return Invoice(
        supplier_name=gen.SUPPLIERS[inv[2]][0], invoice_number=inv[3], invoice_date=inv[4], due_date=inv[5],
        po_number=inv[6], currency=inv[7],
        lines=[Line(description=d, quantity=q, unit=u, unit_price=p, amount=round(q * p, 2)) for d, q, u, p in inv[8]],
        subtotal=sub, tax=tax or None, shipping=ship or None, total=total, document_note=None, unreadable=[],
    )


def test_every_demo_invoice_gets_exactly_its_flags():
    books = Books(ROOT / "data")
    keys = [(inv[2], norm(inv[3])) for inv in gen.INVOICES]
    seen = {k for k in keys if keys.count(k) > 1}  # the pipeline marks repeats in the batch this way
    for inv in gen.INVOICES:
        res = check(perfect_reading(inv), books, seen)
        assert sorted({f.code for f in res.flags}) == sorted(inv[12]), (inv[1], [f.message for f in res.flags])


def test_due_date_from_supplier_terms():
    inv = gen.INVOICES[2]  # PacBag, net 15
    res = check(perfect_reading(inv), Books(ROOT / "data"), set())
    assert res.supplier_id == "S02" and res.due_by_terms == "2026-12-17"


@pytest.mark.parametrize("name,sid", [("PACBAG PACKAGING CO", "S02"), ("Andes Importers", "S01"), ("Cascade Freight and Logistics", "S03"), ("Totally Unknown Ltd", None)])
def test_supplier_matching(name, sid):
    s = Books(ROOT / "data").find_supplier(name)
    assert (s["supplier_id"] if s else None) == sid


def test_missing_po_and_hard_to_read():
    inv = perfect_reading(gen.INVOICES[0]).model_copy(update={"po_number": None, "unreadable": ["total"]})
    codes = {f.code for f in check(inv, Books(ROOT / "data"), set()).flags}
    assert codes == {"missing_po", "hard_to_read"}


def test_pipeline_flags_every_copy_whatever_the_file_order(tmp_path):
    from types import SimpleNamespace as NS
    from invoice_agent.pipeline import process_folder

    folder = tmp_path / "in"
    folder.mkdir()
    by_name = {}
    for inv in gen.INVOICES:
        (folder / inv[1]).write_bytes(b"x")
        by_name[inv[1]] = perfect_reading(inv)
    reader = NS(read=lambda path: NS(invoice=by_name[path.name], problem=None, seconds=0.0, input_tokens=0, output_tokens=0))
    results = process_folder(folder, Books(ROOT / "data"), reader, tmp_path / "results.json")
    flagged = {r["file"] for r in results if any(f["code"] == "duplicate" for f in r["flags"])}
    assert {"pacbag-PB-5578.pdf", "pacbag-PB-5578-copy.pdf", "cascade-CF-88120.pdf"} == flagged
