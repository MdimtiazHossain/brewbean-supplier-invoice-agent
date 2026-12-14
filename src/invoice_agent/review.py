"""A small local web page to review invoices: the document on the left, what was read and the flags on the right.
Approve or reject; approved invoices go to work/approved.csv (ready to import into accounting). Runs on 127.0.0.1 only."""
from __future__ import annotations

import csv
import html
import json
import os
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

from .extract import MEDIA

APPROVED_COLS = ["supplier_id", "supplier_name", "invoice_number", "invoice_date", "due_date", "currency", "total",
                 "po_number", "file", "approved_at", "note"]

LABELS = {
    "duplicate": "Possible duplicate", "math_error": "Numbers don't add up", "qty_over_po": "Billed more than ordered",
    "price_over_po": "Price higher than agreed", "po_not_found": "PO number not found",
    "po_wrong_supplier": "PO belongs to another supplier", "not_on_po": "Item not on the PO", "missing_po": "No PO number",
    "unknown_supplier": "Unknown supplier", "supplier_not_approved": "Supplier not approved",
    "currency_mismatch": "Unexpected currency", "bad_date": "Date problem", "hard_to_read": "Part of the page was hard to read",
    "not_read": "Couldn't read this file",
}

CSS = """
:root{--ink:#1f1a17;--muted:#6b625b;--line:#e7e2db;--bg:#f6f4f0;--card:#fff;--brand:#2b1d14;--accent:#8a4b2a;
--ok:#166534;--ok-bg:#e7f5ec;--warn:#9a3412;--warn-bg:#fff1e6;--bad:#b91c1c;--info:#1e40af;--info-bg:#e8eefc}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;margin:0;color:var(--ink);background:var(--bg)}
a{color:inherit}:focus-visible{outline:3px solid #f59e0b;outline-offset:2px;border-radius:4px}
header{background:var(--brand);color:#fff;padding:14px clamp(16px,4vw,40px);display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}.brand{font-size:18px;font-weight:700;margin:0}.sub{color:#d9cbbf;font-size:13px}
main{padding:24px clamp(16px,4vw,40px);max-width:1280px;margin:0 auto}
h2{font-size:22px;margin:0 0 4px}h3{font-size:15px;margin:0 0 10px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.lead{color:var(--muted);margin:0 0 20px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:22px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.tile b{display:block;font-size:28px;line-height:1.1}.tile span{color:var(--muted);font-size:13px}
.tile.warn b{color:var(--warn)}.tile.ok b{color:var(--ok)}
table{border-collapse:collapse;width:100%}
.list{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.list th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);text-align:left;padding:10px 14px;background:#faf8f5;border-bottom:1px solid var(--line)}
.list td{padding:12px 14px;border-bottom:1px solid var(--line);vertical-align:middle}
.list tr:last-child td{border-bottom:0}.list tbody tr{position:relative}.list tbody tr:hover{background:#fbf8f4}
.list td a.row{text-decoration:none;font-weight:600}.list td a.row::after{content:"";position:absolute;inset:0}
.small{font-size:13px;color:var(--muted)}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:13px;font-weight:600;white-space:nowrap}
.b-ok{background:var(--ok-bg);color:var(--ok)}.b-warn{background:var(--warn-bg);color:var(--warn)}
.b-done{background:var(--info-bg);color:var(--info)}.b-no{background:#efedea;color:#555}
.list tr.decided{opacity:.6}.issue{color:var(--warn);font-weight:600}.due-soon{color:var(--warn);font-weight:600}.due-late{color:var(--bad);font-weight:700}
.back{display:inline-block;margin-bottom:14px;color:var(--muted);text-decoration:none}.back:hover{color:var(--ink)}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:18px}
.due-under{text-align:right}.amount{font-size:30px;font-weight:700;font-variant-numeric:tabular-nums;text-align:right}
.split{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:20px;align-items:start}
.doc{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;height:calc(100vh - 220px);min-height:520px;position:sticky;top:16px}
.doc iframe,.doc img{width:100%;height:100%;border:0;object-fit:contain;display:block;background:#fff}
.open-doc{display:none}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:16px}
.flag{border-left:4px solid var(--warn);padding:10px 12px;background:var(--warn-bg);border-radius:0 8px 8px 0;margin:0 0 10px}
.flag b{display:block;color:var(--warn)}.clean{border-left:4px solid var(--ok);padding:10px 12px;background:var(--ok-bg);border-radius:0 8px 8px 0;margin:0 0 10px}
.err{border-left:4px solid var(--bad);padding:10px 12px;background:#fee2e2;border-radius:0 8px 8px 0;margin:0 0 12px;font-weight:600}
label.tick{display:flex;gap:10px;align-items:center;padding:10px 0;font-weight:600;cursor:pointer}label.tick input{width:20px;height:20px}
textarea{width:100%;font:inherit;padding:10px;border:1px solid #cfc8bf;border-radius:8px;margin:4px 0 12px;resize:vertical}
.actions{display:flex;gap:10px;flex-wrap:wrap}
button{font:inherit;font-weight:600;padding:11px 18px;border-radius:8px;border:1px solid transparent;cursor:pointer;min-height:44px}
.approve{background:var(--ok);color:#fff;flex:1}.approve:disabled{background:#9db8a6;cursor:not-allowed}
.reject{background:#fff;color:var(--bad);border-color:#e3b5b5}
.facts th{width:42%;font-weight:500;color:var(--muted);text-align:left;padding:7px 0;border-bottom:1px solid var(--line)}
.facts td{padding:7px 0;border-bottom:1px solid var(--line)}.facts tr.total td,.facts tr.total th{font-weight:700;color:var(--ink);border-bottom:0}
.lines th{font-size:12px;text-transform:uppercase;color:var(--muted);text-align:left;padding:6px 8px 6px 0;border-bottom:1px solid var(--line)}
.lines td{padding:8px 8px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}.lines th.num,.lines td.num{text-align:right}
@media (max-width:820px){
 .split{grid-template-columns:1fr}.doc{position:static;height:auto;min-height:0;max-height:none}
 .doc iframe{display:none}.doc img{height:auto}.open-doc{display:block;padding:14px;text-align:center;font-weight:600}
 .list thead{display:none}.list tr{display:grid;grid-template-columns:1fr auto;gap:2px 12px;padding:12px 14px;border-bottom:1px solid var(--line)}
 .list td{padding:0;border:0}.list td.c-due,.list td.c-issue{grid-column:1}.list td.c-amt{grid-column:2;grid-row:1}
 .list td.c-status{grid-column:2;grid-row:2 / span 2;text-align:right;align-self:center}
 .amount{font-size:24px;text-align:left}.due-under{text-align:left}
 .tiles{grid-template-columns:repeat(3,1fr);gap:8px}.tile{padding:10px}.tile b{font-size:22px}.tile span{font-size:12px}
}
"""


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
        return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                f"<title>{esc(title)} · Brew &amp; Bean invoices</title><style>{CSS}</style></head><body>"
                "<header><a class='brand' href='/'>Brew &amp; Bean · Supplier invoices</a>"
                "<span class='sub'>Claude reads each invoice and checks it. You decide what gets paid.</span></header>"
                f"<main>{body}</main></body></html>")

    def status_badge(self, it: dict) -> str:
        if it["decision"] == "approved":
            return "<span class='badge b-done'>Approved</span>"
        if it["decision"]:
            return "<span class='badge b-no'>Rejected</span>"
        return "<span class='badge b-ok'>Ready</span>" if it["status"] == "ready" else "<span class='badge b-warn'>Needs check</span>"

    @staticmethod
    def due_text(day: str | None, done: bool) -> str:
        if not day:
            return "<span class='small'>No due date</span>"
        try:
            days = (date.fromisoformat(day) - date.today()).days
        except ValueError:
            return esc(day)
        pretty = date.fromisoformat(day).strftime("%d %b %Y")
        if done:
            return f"<span class='small'>{pretty}</span>"
        if days < 0:
            return f"<span class='due-late'>Overdue {-days} day{'s' if days != -1 else ''}</span><div class='small'>{pretty}</div>"
        if days == 0:
            return f"<span class='due-late'>Due today</span><div class='small'>{pretty}</div>"
        rel = f"in {days} day{'s' if days != 1 else ''}"
        return f"<span class='{'due-soon' if days <= 7 else ''}'>Due {rel}</span><div class='small'>{pretty}</div>"

    @staticmethod
    def issue_text(flags: list[dict]) -> str:
        if not flags:
            return "<span class='small'>No problems found</span>"
        first = esc(LABELS.get(flags[0]["code"], flags[0]["code"]))
        more = f" <span class='small'>+{len(flags) - 1} more</span>" if len(flags) > 1 else ""
        return f"<span class='issue'>{first}</span>{more}"

    def index(self) -> str:
        items = self.load()
        open_ = [i for i in items if not i["decision"]]
        check = [i for i in open_ if i["status"] != "ready"]
        ready = [i for i in open_ if i["status"] == "ready"]

        def amount(group):
            tot: dict[str, float] = {}
            for i in group:
                inv = i["invoice"] or {}
                tot[inv.get("currency") or "?"] = tot.get(inv.get("currency") or "?", 0) + (inv.get("total") or 0)
            return " + ".join(f"{c} {v:,.0f}" for c, v in sorted(tot.items())) or "nothing"

        order = {"needs_check": 0, "ready": 1}
        items_sorted = sorted(items, key=lambda i: (1 if i["decision"] else 0, order.get(i["status"], 0),
                                                    i["due_by_terms"] or (i["invoice"] or {}).get("due_date") or "9999"))
        rows = []
        for it in items_sorted:
            inv = it["invoice"] or {}
            total = f"{esc(inv.get('currency'))} {inv['total']:,.2f}" if inv.get("total") is not None else "?"
            rows.append(
                f"<tr{' class=decided' if it['decision'] else ''}><td><a class='row' href='/inv/{it['id']}'>{esc(inv.get('supplier_name') or it['file'])}</a>"
                f"<div class='small'>Invoice {esc(inv.get('invoice_number') or '?')} · {esc(it['file'])}</div></td>"
                f"<td class='c-issue'>{self.issue_text(it['flags'])}</td>"
                f"<td class='c-due'>{self.due_text(it['due_by_terms'] or inv.get('due_date'), bool(it['decision']))}</td>"
                f"<td class='num c-amt'><b>{total}</b></td><td class='c-status'>{self.status_badge(it)}</td></tr>")
        tiles = (f"<div class='tiles'><div class='tile warn'><b>{len(check)}</b><span>need your check · {amount(check)}</span></div>"
                 f"<div class='tile ok'><b>{len(ready)}</b><span>look fine, ready to approve · {amount(ready)}</span></div>"
                 f"<div class='tile'><b>{len(items) - len(open_)}</b><span>already decided</span></div></div>")
        lead = ("Problems are listed first. Open an invoice to see the page next to what Claude read."
                if items else "No invoices yet. Run <code>invoice-agent process</code> first.")
        return self.page("Invoices", f"<h2>Supplier invoices</h2><p class='lead'>{lead}</p>{tiles}"
                         "<table class='list'><thead><tr><th>Supplier</th><th>Problem</th><th>Pay by</th>"
                         "<th class='num'>Amount</th><th>Status</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")

    def detail(self, item_id: int, error: str | None = None) -> str:
        it = next((x for x in self.load() if x["id"] == item_id), None)
        if it is None:
            return self.page("Not found", "<p>Invoice not found. <a href='/'>Back to all invoices</a></p>")
        src = f"/file/{esc(it['file'])}"
        is_pdf = it["file"].lower().endswith(".pdf")
        doc = (f"<iframe src='{src}' title='Invoice {esc(it['file'])}'></iframe>" if is_pdf
               else f"<img src='{src}' alt='Photo of invoice {esc(it['file'])}'>")
        open_doc = f"<a class='open-doc' href='{src}' target='_blank' rel='noopener'>Open the invoice ({esc(it['file'])}) &rarr;</a>"
        inv = it["invoice"] or {}
        cur = inv.get("currency") or ""

        def m(x):
            return f"{cur} {money(x)}" if x is not None else "—"
        fields = [("Invoice number", inv.get("invoice_number")), ("Invoice date", inv.get("invoice_date")),
                  ("Due date on invoice", inv.get("due_date")), ("Pay by (our terms)", it["due_by_terms"]),
                  ("Purchase order", inv.get("po_number")),
                  ("Supplier", f"{inv.get('supplier_name') or '—'} ({it['supplier_id'] or 'not in our list'})"),
                  ("Subtotal", m(inv.get("subtotal"))), ("Tax", m(inv.get("tax"))), ("Shipping", m(inv.get("shipping")))]
        if inv.get("document_note"):
            fields.append(("Note on the page", inv.get("document_note")))
        ftab = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v if v not in (None, '') else '—')}</td></tr>" for k, v in fields)
        ftab += f"<tr class='total'><th>Total</th><td>{esc(m(inv.get('total')))}</td></tr>"
        ltab = "".join(f"<tr><td>{esc(ln['description'])}</td><td class='num'>{ln['quantity']:g} {esc(ln.get('unit') or '')}</td>"
                       f"<td class='num'>{ln['unit_price']:,.2f}</td><td class='num'>{ln['amount']:,.2f}</td></tr>" for ln in inv.get("lines", []))
        flags = "".join(f"<div class='flag'><b>{esc(LABELS.get(f['code'], f['code']))}</b>{esc(f['message'])}</div>" for f in it["flags"]) \
            or "<div class='clean'><b>No problems found.</b> It matches the supplier list, the PO and the maths. It still needs your OK.</div>"
        if it["decision"]:
            note = f" · {esc(it['decision_note'])}" if it["decision_note"] else ""
            action = f"<p>Decision: {self.status_badge(it)}{note}</p>"
        else:
            tick = ("<label class='tick'><input type='checkbox' name='checked' value='1' id='chk'> "
                    "I checked these problems and still want to approve</label>") if it["flags"] else ""
            disabled = " disabled" if it["flags"] else ""
            action = (f"<form method='post' action='/decide/{it['id']}'>{tick}"
                      "<textarea name='note' rows='2' placeholder='Note for the record (optional)' aria-label='Note'></textarea>"
                      f"<div class='actions'><button class='approve' id='ok' name='decision' value='approved'{disabled}>Approve for payment</button>"
                      "<button class='reject' name='decision' value='rejected'>Reject</button></div></form>"
                      "<script>var c=document.getElementById('chk'),b=document.getElementById('ok');"
                      "if(c){c.addEventListener('change',function(){b.disabled=!c.checked})}</script>")
        err = f"<div class='err' role='alert'>{esc(error)}</div>" if error else ""
        heading = (f"<div class='top'><div><h2>{esc(inv.get('supplier_name') or it['file'])}</h2>"
                   f"<div class='small'>Invoice {esc(inv.get('invoice_number') or '?')} · {self.status_badge(it)}</div></div>"
                   f"<div><div class='amount'>{esc(m(inv.get('total')))}</div>"
                   f"<div class='small due-under'>{self.due_text(it['due_by_terms'] or inv.get('due_date'), bool(it['decision']))}</div></div></div>")
        n = len(it["flags"])
        flag_title = f"{n} problem{'s' if n != 1 else ''} found" if n else "Check result"
        return self.page(it["file"], f"<a class='back' href='/'>&larr; All invoices</a>{heading}<div class='split'>"
                         f"<div class='doc'>{doc}{open_doc}</div><div>"
                         f"<div class='card'>{err}<h3>{flag_title}</h3>{flags}{action}</div>"
                         f"<div class='card'><h3>What Claude read</h3><table class='facts'>{ftab}</table></div>"
                         f"<div class='card'><h3>Lines</h3><table class='lines'><tr><th>Item</th><th class='num'>Qty</th>"
                         f"<th class='num'>Price</th><th class='num'>Amount</th></tr>{ltab}</table></div>"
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
