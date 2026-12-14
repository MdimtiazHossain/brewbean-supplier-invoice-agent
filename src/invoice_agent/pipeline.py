"""Process a folder of invoices into results.json, which the review page reads."""
from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .checks import Books, check, norm
from .extract import MEDIA


def process_folder(folder: Path, books: Books, extractor, results_path: Path, only: list[str] | None = None) -> list[dict]:
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in MEDIA)
    if only:
        files = [p for p in files if p.name in only]
    # read everything first, so every copy of a repeated invoice is flagged, not just the later file
    readings = [(path, extractor.read(path)) for path in files]
    def key(inv):
        sup = books.find_supplier(inv.supplier_name)
        return (sup["supplier_id"] if sup else norm(inv.supplier_name), norm(inv.invoice_number))
    counts = Counter(key(ex.invoice) for _, ex in readings if ex.invoice is not None)
    batch_seen = {k for k, n in counts.items() if n > 1}
    results = []
    for i, (path, ex) in enumerate(readings, 1):
        item = {
            "id": i, "file": path.name, "processed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "seconds": ex.seconds, "input_tokens": ex.input_tokens, "output_tokens": ex.output_tokens,
            "decision": None, "decision_note": None,
        }
        if ex.invoice is None:
            item.update(invoice=None, supplier_id=None, flags=[{"code": "not_read", "message": ex.problem}],
                        due_by_terms=None, status="needs_check")
        else:
            c = check(ex.invoice, books, batch_seen)
            item.update(invoice=ex.invoice.model_dump(), supplier_id=c.supplier_id, flags=[asdict(f) for f in c.flags],
                        due_by_terms=c.due_by_terms, status="needs_check" if c.flags else "ready")
        results.append(item)
        print(f"{item['file']:<30} {item['status']:<12} {ex.seconds:>5.1f}s  " + ", ".join(f["code"] for f in item["flags"]), flush=True)
    tmp = results_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(results, indent=2), encoding="utf-8")
    os.replace(tmp, results_path)
    return results
