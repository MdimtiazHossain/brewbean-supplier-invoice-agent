import csv
import json
from pathlib import Path
from types import SimpleNamespace as NS

from invoice_agent.extract import Extractor
from invoice_agent.models import Invoice
from invoice_agent.review import ReviewApp

ROOT = Path(__file__).resolve().parents[1]
INV = {"supplier_name": "PacBag Packaging Co.", "invoice_number": "PB-1", "invoice_date": "2026-12-01", "due_date": None,
       "po_number": "PO-1042", "currency": "USD", "lines": [], "subtotal": 10.0, "tax": None, "shipping": None,
       "total": 10.0, "document_note": None, "unreadable": []}


def make_app(tmp_path, flags):
    res = tmp_path / "results.json"
    res.write_text(json.dumps([{"id": 1, "file": "x.pdf", "invoice": INV, "supplier_id": "S02", "flags": flags,
                                "due_by_terms": "2026-12-16", "status": "needs_check" if flags else "ready",
                                "decision": None, "decision_note": None}]))
    return ReviewApp(res, ROOT / "invoices", tmp_path / "approved.csv")


def test_flagged_invoice_needs_the_tick(tmp_path):
    app = make_app(tmp_path, [{"code": "math_error", "message": "x"}])
    assert "Tick" in app.decide(1, "approved", "", checked=False)
    assert app.decide(1, "approved", "ok after call", checked=True) is None
    rows = list(csv.DictReader(open(tmp_path / "approved.csv")))
    assert rows[0]["invoice_number"] == "PB-1" and rows[0]["due_date"] == "2026-12-16"
    assert "Already" in app.decide(1, "rejected", "", False)


def test_second_copy_cannot_be_approved(tmp_path):
    app = make_app(tmp_path, [])
    items = app.load()
    items.append(dict(items[0], id=2, file="x-copy.pdf"))
    app.save(items)
    assert app.decide(1, "approved", "", checked=False) is None
    assert "already approved" in app.decide(2, "approved", "", checked=True)


def test_pages_escape_text(tmp_path):
    app = make_app(tmp_path, [{"code": "x", "message": "<script>alert(1)</script>"}])
    assert "<script>alert" not in app.detail(1) and "&lt;script&gt;" in app.detail(1)


def test_extractor_sends_pdf_and_reads_result():
    calls = []

    def parse(**kw):
        calls.append(kw)
        return NS(stop_reason="end_turn", parsed_output=Invoice(**INV),
                  usage=NS(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0, cache_creation_input_tokens=0))

    ex = Extractor(client=NS(beta=NS(messages=NS(parse=parse))), model="claude-haiku-5-5")
    out = ex.read(ROOT / "invoices" / "andes-A-2291.pdf")
    assert out.invoice.invoice_number == "PB-1" and out.problem is None
    block = calls[0]["messages"][0]["content"][0]
    assert block["type"] == "document" and block["source"]["media_type"] == "application/pdf"
    assert "fallbacks" not in calls[0]  # Haiku has no server-side fallback
    photo = Extractor(client=NS(beta=NS(messages=NS(parse=parse))), model="claude-opus-5-5")
    photo.read(ROOT / "invoices" / "pacbag-PB-5601-photo.jpg")
    assert calls[1]["messages"][0]["content"][0]["type"] == "image" and calls[1]["fallbacks"] == "default"


def test_refusal_is_reported():
    def parse(**kw):
        return NS(stop_reason="refusal", parsed_output=None, usage=NS(input_tokens=1, output_tokens=0))
    out = Extractor(client=NS(beta=NS(messages=NS(parse=parse))), model="claude-haiku-5-5").read(ROOT / "invoices" / "andes-A-2291.pdf")
    assert out.invoice is None and "declined" in out.problem
