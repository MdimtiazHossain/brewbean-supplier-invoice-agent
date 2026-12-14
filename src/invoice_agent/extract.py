"""Claude reads one invoice (PDF or photo) and returns the printed fields. No checking here: that is done in code."""
from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic

from .models import Invoice

DEFAULT_MODEL = os.environ.get("BREWBEAN_MODEL", "claude-opus-5-5")
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1", "claude-opus-5"}
MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}

INSTRUCTIONS = """This is a supplier invoice sent to Brew & Bean Coffee Co. (we are the buyer; ignore our own name and address).
Copy what is printed into the fields. Rules:
- Copy numbers exactly as printed. Do NOT fix or recalculate anything, even if the maths looks wrong.
- Dates as YYYY-MM-DD. Currency as a 3-letter code (C$ means CAD).
- Use null for anything that is not printed. Never guess a PO number.
- One entry in lines per printed line item. Shipping or freight shown in the totals area goes in shipping, not in lines.
- If any field is hard to read (blur, cut off), still give your best reading and list the field name in unreadable."""


@dataclass
class Extraction:
    invoice: Invoice | None
    problem: str | None
    seconds: float
    input_tokens: int = 0
    output_tokens: int = 0


def file_block(path: Path) -> dict:
    media = MEDIA.get(path.suffix.lower())
    if media is None:
        raise ValueError(f"unsupported file type: {path.name}")
    data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    kind = "document" if media == "application/pdf" else "image"
    return {"type": kind, "source": {"type": "base64", "media_type": media, "data": data}}


class Extractor:
    def __init__(self, client: Any | None = None, model: str = DEFAULT_MODEL, effort: str = "medium"):
        self.client = client or anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def read(self, path: Path) -> Extraction:
        start = time.monotonic()
        extra: dict = {}
        if self.model in FALLBACK_MODELS:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            resp = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                messages=[{"role": "user", "content": [file_block(path), {"type": "text", "text": INSTRUCTIONS}]}],
                output_format=Invoice,
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort},
                **extra,
            )
        except anthropic.APIStatusError as exc:
            return Extraction(None, f"API error {exc.status_code}: {exc.message}", round(time.monotonic() - start, 2))
        except anthropic.APIConnectionError as exc:
            return Extraction(None, f"connection error: {exc}", round(time.monotonic() - start, 2))
        u = resp.usage
        tin = (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0)
        secs = round(time.monotonic() - start, 2)
        if resp.stop_reason == "refusal":
            return Extraction(None, "the model declined this file", secs, tin, u.output_tokens)
        if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
            return Extraction(None, "could not read a complete result", secs, tin, u.output_tokens)
        return Extraction(resp.parsed_output, None, secs, tin, u.output_tokens)
