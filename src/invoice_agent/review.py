"""A small local web page to review invoices: the document on the left, what was read and the flags on the right.
Approve or reject; approved invoices go to work/approved.csv (ready to import into accounting). Runs on 127.0.0.1 only."""
from __future__ import annotations

import csv
import html
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

from .extract import MEDIA

APPROVED_COLS = ["supplier_id", "supplier_name", "invoice_number", "invoice_date", "due_date", "currency", "total",
                 "po_number", "file", "approved_at", "note"]

CSS = """body{font:14px/1.45 system-ui,Segoe UI,sans-serif;margin:0;color:#1d1d1f;background:#f6f5f2}
header{background:#2b1d14;color:#fff;padding:14px 24px}header a{color:#fff;text-decoration:none}h1{font-size:18px;margin:0}
main{padding:20px 24px}table{border-collapse:collapse;width:100%;background:#fff}th,td{padding:8px 10px;border-bottom:1px solid #e5e2dc;text-align:left;vertical-align:top}
th{background:#efebe4;font-weight:600}td.num{text-align:right;font-variant-numeric:tabular-nums}
.pill{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;margin:1px}.ok{background:#dff3e4;color:#14532d}.warn{background:#fde8d7;color:#7c2d12}
.done{background:#e0e7ff;color:#1e3a8a}.no{background:#eee;color:#444}.split{display:grid;grid-template-columns:1.1fr 1fr;gap:20px}
.doc{background:#fff;height:80vh}.doc iframe,.doc img{width:100%;height:100%;border:0;object-fit:contain}.card{background:#fff;padding:14px 16px;margin-bottom:14px;border-radius:8px}
.flag{border-left:4px solid #c2410c;padding:6px 10px;background:#fff7ed;margin:6px 0}button{font:inherit;padding:8px 16px;border-radius:6px;border:0;cursor:pointer}
.approve{background:#15803d;color:#fff}.reject{background:#b91c1c;color:#fff}textarea{width:100%;font:inherit}"""


def money(x) -> str | None:
    return None if x is None else f"{x:,.2f}"


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


class ReviewApp:
    def __init__(self, results_path: Path, invoices_dir: Path, approved_csv: Path):
        self.results_path, self.invoices_dir, self.approved_csv = results_path, invoices_dir, approved_csv

    def load(self) -> list[dict]:
        return json.loads(self.results_path.read_text(encoding="utf-8")) if self.results_path.exists() else []

    def save(self, items: list[dict]) -> None:
        tmp = self.results_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
        os.replace(tmp, self.results_path)

    def already_approved(self, supplier: str, number: str) -> bool:
        if not self.approved_csv.exists():
            return False
        with open(self.approved_csv, newline="", encoding="utf-8") as f:
            return any((r["supplier_id"] or r["supplier_name"]) == supplier and
                       r["invoice_number"].strip().lower() == number.strip().lower() for r in csv.DictReader(f))

    def decide(self, item_id: int, decision: str, note: str, checked: bool) -> str | None:
        items = self.load()
        item = next((x for x in items if x["id"] == item_id), None)
        if item is None:
            return "Invoice not found."
        if item["decision"]:
            return f"Already {item['decision']}."
        if decision == "approved":
            if item["invoice"] is None:
                return "This file could not be read, so it can't be approved here."
            if item["flags"] and not checked:
                return "This invoice has flags. Tick 'I checked the flags' to approve it anyway."
            inv = item["invoice"]
            if self.already_approved(item["supplier_id"] or inv["supplier_name"], inv["invoice_number"]):
                return f"Invoice {inv['invoice_number']} from this supplier is already approved. Reject this copy."
            new = not self.approved_csv.exists()
            self.approved_csv.parent.mkdir(parents=True, exist_ok=True)
            with open(self.approved_csv, "a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=APPROVED_COLS)
                if new:
                    w.writeheader()
                w.writerow({"supplier_id": item["supplier_id"] or "", "supplier_name": inv["supplier_name"],
                            "invoice_number": inv["invoice_number"], "invoice_date": inv["invoice_date"],
                            "due_date": item["due_by_terms"] or inv["due_date"], "currency": inv["currency"],
                            "total": inv["total"], "po_number": inv["po_number"] or "", "file": item["file"],
                            "approved_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), "note": note})
        item["decision"], item["decision_note"] = decision, note
        self.save(items)
        return None

    # ---- pages ---------------------------------------------------------------
    def page(self, title: str, body: str) -> str:
        return (f"<!doctype html><html><head><meta charset='utf-8'><title>{esc(title)}</title><style>{CSS}</style></head>"
                f"<body><header><h1><a href='/'>Brew &amp; Bean · Supplier invoices</a></h1></header><main>{body}</main></body></html>")

    def status_pill(self, it: dict) -> str:
        if it["decision"]:
            return f"<span class='pill {'done' if it['decision'] == 'approved' else 'no'}'>{esc(it['decision'])}</span>"
        return "<span class='pill ok'>ready</span>" if it["status"] == "ready" else "<span class='pill warn'>check</span>"

    def index(self) -> str:
        items = self.load()
        rows = []
        for it in items:
            inv = it["invoice"] or {}
            flags = "".join(f"<span class='pill warn'>{esc(f['code'])}</span>" for f in it["flags"]) or "<span class='pill ok'>no flags</span>"
            rows.append(f"<tr><td><a href='/inv/{it['id']}'>{esc(it['file'])}</a></td><td>{esc(inv.get('supplier_name'))}</td>"
                        f"<td>{esc(inv.get('invoice_number'))}</td><td class='num'>{esc(inv.get('currency'))} {inv.get('total', 0):,.2f}</td>"
                        f"<td>{esc(it['due_by_terms'] or inv.get('due_date'))}</td><td>{flags}</td><td>{self.status_pill(it)}</td></tr>")
        waiting = sum(1 for i in items if not i["decision"])
        return self.page("Invoices", f"<p>{len(items)} invoices, {waiting} waiting for a decision. Click one to review it.</p>"
                         "<table><tr><th>File</th><th>Supplier</th><th>Invoice</th><th>Total</th><th>Pay by</th><th>Flags</th><th>Status</th></tr>"
                         + "".join(rows) + "</table>")

    def detail(self, item_id: int, error: str | None = None) -> str:
        it = next((x for x in self.load() if x["id"] == item_id), None)
        if it is None:
            return self.page("Not found", "<p>Invoice not found.</p>")
        src = f"/file/{esc(it['file'])}"
        doc = f"<iframe src='{src}'></iframe>" if it["file"].lower().endswith(".pdf") else f"<img src='{src}' alt='invoice'>"
        inv = it["invoice"] or {}
        fields = [("Supplier", inv.get("supplier_name")), ("Supplier ID", it["supplier_id"] or "not found"),
                  ("Invoice no.", inv.get("invoice_number")), ("Invoice date", inv.get("invoice_date")),
                  ("Due date printed", inv.get("due_date")), ("Pay by (our terms)", it["due_by_terms"]),
                  ("PO", inv.get("po_number")), ("Currency", inv.get("currency")), ("Subtotal", money(inv.get("subtotal"))),
                  ("Tax", money(inv.get("tax"))), ("Shipping", money(inv.get("shipping"))), ("Total", money(inv.get("total"))),
                  ("Note on page", inv.get("document_note"))]
        ftab = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in fields)
        ltab = "".join(f"<tr><td>{esc(ln['description'])}</td><td class='num'>{ln['quantity']:g} {esc(ln.get('unit') or '')}</td>"
                       f"<td class='num'>{ln['unit_price']}</td><td class='num'>{ln['amount']:,.2f}</td></tr>" for ln in inv.get("lines", []))
        flags = "".join(f"<div class='flag'><b>{esc(f['code'])}</b>: {esc(f['message'])}</div>" for f in it["flags"]) or "<p>No problems found. Still needs your approval.</p>"
        if it["decision"]:
            action = f"<p>Decision: {self.status_pill(it)} {esc(it['decision_note'] or '')}</p>"
        else:
            tick = "<label><input type='checkbox' name='checked' value='1'> I checked the flags</label><br>" if it["flags"] else ""
            action = (f"<form method='post' action='/decide/{it['id']}'>{tick}<textarea name='note' rows='2' placeholder='Note (optional)'></textarea><br>"
                      "<button class='approve' name='decision' value='approved'>Approve for payment</button> "
                      "<button class='reject' name='decision' value='rejected'>Reject</button></form>")
        err = f"<div class='flag'>{esc(error)}</div>" if error else ""
        return self.page(it["file"], f"<p><a href='/'>&larr; all invoices</a></p><div class='split'><div class='doc'>{doc}</div><div>"
                         f"<div class='card'>{err}<h3>Flags</h3>{flags}{action}</div>"
                         f"<div class='card'><h3>What was read</h3><table>{ftab}</table></div>"
                         f"<div class='card'><h3>Lines</h3><table><tr><th>Item</th><th>Qty</th><th>Price</th><th>Amount</th></tr>{ltab}</table></div>"
                         "</div></div>")

    def handler(self):
        app = self

        class H(BaseHTTPRequestHandler):
            def _send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                p = unquote(self.path.split("?")[0])
                if p == "/":
                    return self._send(200, app.index().encode())
                if p.startswith("/inv/") and p[5:].isdigit():
                    return self._send(200, app.detail(int(p[5:])).encode())
                if p.startswith("/file/"):
                    name = Path(p[6:]).name  # no folders, no ../
                    f = app.invoices_dir / name
                    if f.suffix.lower() in MEDIA and f.is_file():
                        return self._send(200, f.read_bytes(), MEDIA[f.suffix.lower()])
                return self._send(404, b"Not found", "text/plain")

            def do_POST(self):
                p = self.path
                if not (p.startswith("/decide/") and p[8:].isdigit()):
                    return self._send(404, b"Not found", "text/plain")
                n = int(self.headers.get("Content-Length", 0) or 0)
                form = parse_qs(self.rfile.read(min(n, 10000)).decode("utf-8", "replace"))
                decision = form.get("decision", [""])[0]
                if decision not in ("approved", "rejected"):
                    return self._send(400, b"Bad decision", "text/plain")
                err = app.decide(int(p[8:]), decision, form.get("note", [""])[0][:500], form.get("checked", [""])[0] == "1")
                if err:
                    return self._send(200, app.detail(int(p[8:]), err).encode())
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()

            def log_message(self, *a):
                pass

        return H


def serve(app: ReviewApp, port: int = 8790) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), app.handler())
    print(f"Review page: http://localhost:{port}  (Ctrl+C to stop)")
    srv.serve_forever()
