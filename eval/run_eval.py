"""Read all 12 demo invoices with Claude, then score the fields and the flags against the answer key.

    python eval/run_eval.py          (uses BREWBEAN_MODEL, default claude-opus-5-5)
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from invoice_agent.checks import Books  # noqa: E402
from invoice_agent.extract import Extractor  # noqa: E402
from invoice_agent.pipeline import process_folder  # noqa: E402

PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
FIELDS = ["supplier_name", "invoice_number", "invoice_date", "due_date", "po_number", "currency", "subtotal", "tax", "shipping", "total"]


def same(field, exp, got) -> bool:
    if field in ("tax", "shipping") and not exp:
        return got in (None, 0, 0.0)
    if isinstance(exp, float) or isinstance(exp, int) and not isinstance(exp, bool):
        return got is not None and abs(float(got) - float(exp)) <= 0.01
    return (exp or "").strip().lower() == (got or "").strip().lower()


def main() -> int:
    key = {a["file"]: a for a in json.loads((ROOT / "data" / "answer_key.json").read_text())}
    ex = Extractor()
    with tempfile.TemporaryDirectory() as td:
        results = process_folder(ROOT / "invoices", Books(ROOT / "data"), ex, Path(td) / "results.json")
    rows, field_ok, field_n = [], 0, 0
    for r in results:
        a, inv = key[r["file"]], r["invoice"] or {}
        wrong = [f for f in FIELDS if not same(f, a[f], inv.get(f))]
        if len(inv.get("lines", [])) != a["line_count"]:
            wrong.append("line_count")
        field_n += len(FIELDS) + 1
        field_ok += len(FIELDS) + 1 - len(wrong)
        got_flags = sorted({f["code"] for f in r["flags"]})
        rows.append({"file": r["file"], "fields_wrong": "; ".join(f"{w}: expected {a.get(w, a['line_count'])} got {inv.get(w, len(inv.get('lines', [])))}" for w in wrong),
                     "expected_flags": " ".join(sorted(a["expected_flags"])), "got_flags": " ".join(got_flags),
                     "flags_ok": got_flags == sorted(a["expected_flags"]), "seconds": r["seconds"],
                     "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"]})
    out = ROOT / "eval" / "results.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    n = len(rows)
    tin, tout = sum(r["input_tokens"] for r in rows), sum(r["output_tokens"] for r in rows)
    pin, pout = PRICES.get(ex.model, (0, 0))
    print(f"\nModel {ex.model}, {n} invoices")
    print(f"Fields read correctly: {field_ok}/{field_n}")
    print(f"Invoices with every field right: {sum(not r['fields_wrong'] for r in rows)}/{n}")
    print(f"Flags exactly right: {sum(r['flags_ok'] for r in rows)}/{n}")
    print(f"Time per invoice: median {statistics.median(r['seconds'] for r in rows):.1f}s, max {max(r['seconds'] for r in rows):.1f}s")
    print(f"Tokens {tin:,} in / {tout:,} out (about ${tin / 1e6 * pin + tout / 1e6 * pout:.2f})")
    for r in rows:
        if r["fields_wrong"] or not r["flags_ok"]:
            print(f"  {r['file']}: {r['fields_wrong']}  flags expected [{r['expected_flags']}] got [{r['got_flags']}]")
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
