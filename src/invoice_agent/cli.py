"""invoice-agent process | review"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .checks import Books

HERE = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("BREWBEAN_DATA", HERE / "data"))
WORK = Path(os.environ.get("BREWBEAN_WORK", HERE / "work"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="invoice-agent", description="Brew & Bean supplier invoice agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("process", help="read every PDF/photo in a folder and check it")
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "invoices")
    r = sub.add_parser("review", help="open the review page")
    r.add_argument("--port", type=int, default=8790)
    args = ap.parse_args(argv)
    WORK.mkdir(parents=True, exist_ok=True)
    approved = WORK / "approved.csv"
    if args.cmd == "process":
        from .extract import Extractor
        from .pipeline import process_folder
        process_folder(args.folder, Books(DATA, [approved]), Extractor(), WORK / "results.json")
        print(f"Done. Open the review page with: invoice-agent review")
    else:
        from .review import ReviewApp, serve
        serve(ReviewApp(WORK / "results.json", HERE / "invoices", approved), args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
