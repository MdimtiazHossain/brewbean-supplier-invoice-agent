# Brew & Bean supplier invoice agent (Python + Claude)

> **For store owners:** catch overcharges, duplicate bills and maths mistakes before you pay a supplier. Drop in PDFs or phone photos; you approve every payment.
>
> **Tested:** 12/12 invoices flagged correctly, 132/132 fields read right · **Built with:** Python, Claude API (vision + structured output)

An AI agent for the accounts side of a small online coffee store (a **demo store**, Brew & Bean Coffee Co.; every supplier and
invoice here is made up). Drop supplier invoices in a folder, as **PDFs or phone photos**, and in about 2 seconds each it:

1. reads the invoice with Claude: supplier, invoice no., dates, PO, currency, every line, tax, shipping, total
2. checks it against the store's own books: approved suppliers, purchase orders, invoices already paid
3. flags anything wrong: duplicate, wrong maths, more quantity or a higher price than the PO, unknown supplier, missing PO
4. shows everything on a **review page**, the invoice next to what was read, where a person approves or rejects

Nothing is paid automatically. An invoice with flags can only be approved after ticking "I checked these problems", and a second copy
of an invoice that is already approved can't be approved at all. Approved invoices go to `work/approved.csv`, ready to import
into the accounting app.

![Review list](docs/review-list.jpg)

![Invoice detail with a maths error](docs/review-detail.jpg)

## Test results

12 demo invoices in 3 different layouts, one of them a tilted, blurry phone photo. 7 have a planted problem, 5 are clean.
Run with Claude Haiku 5.5 on 14 Dec 2026 (`run-eval.ps1`).

| | Run 1 | Run 2 (after fix) |
|---|---|---|
| Fields read correctly (11 per invoice) | 132 / 132 | **132 / 132** |
| Invoices with every field right | 12 / 12 | **12 / 12** |
| Flags exactly right | 10 / 12 | **12 / 12** |
| Time per invoice | median 2.2 s | median 2.0 s (max 2.7 s) |
| Cost for all 12 | about $0.01 | about $0.01 |

What run 1 found, and the fix: the same invoice (PB-5578) was in the folder twice. Only the file that came second in
alphabetical order was flagged, so the "copy" looked clean and the original was flagged. Which one is the "real" one depends on
file names, so that was luck, not a rule. Fix: the app now reads the whole batch first and flags **every** copy, and the review
page refuses to approve a second copy once one is approved. Tests cover both
(`test_pipeline_flags_every_copy_whatever_the_file_order`, `test_second_copy_cannot_be_approved`).

The planted problems:

| Invoice | Problem | Flag |
|---|---|---|
| andes-A-2304 | 1,400 lb billed, PO was for 1,320 lb | `qty_over_po` |
| andes-A-2317 | $8.40/lb billed, PO price $7.95 (Guatemala Antigua) | `price_over_po` |
| cascade-CF-88120 | already approved and in the ledger | `duplicate` |
| pacbag-PB-5578 + copy | same invoice sent twice | `duplicate` (both) |
| hamilton-HL-0920 | PO-1099 does not exist | `po_not_found` |
| quickprint-QP-77 | supplier not on the approved list | `unknown_supplier` |
| roastworks-RW-3310 | printed total $650.00, real sum $655.56 | `math_error` |

Per-invoice results: `eval/results-run1.csv`, `eval/results.csv`.

## How it works

```
invoices/ (PDF, JPG, PNG)
   │
   ▼
Claude reads each file ──► structured Invoice (Pydantic schema, copied as printed, maths not "fixed")
   │
   ▼
Python checks against data/ ──► suppliers.csv, purchase_orders.csv, ledger.csv (+ work/approved.csv)
   │
   ▼
work/results.json ──► review page (127.0.0.1:8790) ──► person approves / rejects ──► work/approved.csv
```

- **Claude reads, code decides.** Claude only reads the document into a strict schema (`messages.parse` with a Pydantic model).
  Every rule (maths, PO match, duplicates, payment terms) is plain Python, so it is predictable and tested.
- **Read as printed.** The prompt tells the model to copy numbers exactly as printed, even when they are wrong, so a wrong total
  is caught by the check instead of being silently corrected.
- **Hard-to-read parts are reported.** The model lists anything it couldn't read; that becomes a `hard_to_read` flag.
- **Supplier names are matched loosely** ("PACBAG PACKAGING CO." = PacBag Packaging Co.) and the due date is worked out from
  the store's own payment terms, not just the date printed on the invoice.
- **Failures go to a person.** A refusal, an unreadable file or an API error becomes a `not_read` item on the review page.
- **Review page is local only** (127.0.0.1), escapes all text read from invoices, and only serves files from the invoices folder.

## Run it (Windows)

```powershell
cd invoice-agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q          # 13 tests, no API key needed

# set ANTHROPIC_API_KEY as a user environment variable first
powershell -ExecutionPolicy Bypass -File .\run-demo.ps1   # read all invoices, then open the review page
powershell -ExecutionPolicy Bypass -File .\run-eval.ps1   # score against data/answer_key.json
```

Model: `claude-haiku-5-5` in the scripts (cheap and accurate enough here). Set `BREWBEAN_MODEL` to use another one; on Opus and
Sonnet the server-side refusal fallback is turned on.

Make new demo invoices: `python tools/make_invoices.py` (needs `reportlab` and `pillow`, in the `test` extra).

## Files

```
src/invoice_agent/  extract.py (Claude reader), checks.py (rules), pipeline.py, review.py (web page), cli.py
data/               suppliers, purchase orders, ledger, answer key
invoices/           12 demo invoices
eval/run_eval.py    accuracy check
tests/              13 tests
```

---

### Part of the Brew & Bean AI toolkit

Four AI agents built around one demo online store. All data is made up; every score comes from a test set in the repo.

| Project | What it does for a store owner |
| --- | --- |
| [Store support agent](https://github.com/MdimtiazHossain/brewbean-store-support-agent) | Answers customers 24/7, looks up orders safely, hands hard cases to a person |
| [Wholesale lead agent](https://github.com/MdimtiazHossain/brewbean-wholesale-lead-agent) | Sorts wholesale inquiries, prices them, drafts replies you approve |
| [Supplier invoice agent](https://github.com/MdimtiazHossain/brewbean-supplier-invoice-agent) | Reads supplier invoices, catches overcharges and duplicates before you pay |
| [WhatsApp order agent](https://github.com/MdimtiazHossain/brewbean-whatsapp-order-agent) | WhatsApp messages (Banglish too) become confirmed orders, only after the customer says yes |
| [Store assistant for Claude (MCP)](https://github.com/MdimtiazHossain/brewbean-store-mcp) | Ask Claude about orders, stock and sales in plain English |

Want one of these for your store? Contact Imtiaz H. on Upwork or Fiverr.
