from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Line(BaseModel):
    description: str
    quantity: float
    unit: Optional[str] = Field(description="Unit as printed, e.g. lb, each, hours; null if none")
    unit_price: float
    amount: float = Field(description="Line amount as printed")


class Invoice(BaseModel):
    supplier_name: str
    invoice_number: str
    invoice_date: Optional[str] = Field(description="YYYY-MM-DD")
    due_date: Optional[str] = Field(description="YYYY-MM-DD, null if not printed")
    po_number: Optional[str] = Field(description="Purchase order number as printed, null if none")
    currency: str = Field(description="3-letter code, e.g. USD or CAD")
    lines: list[Line]
    subtotal: Optional[float]
    tax: Optional[float] = Field(description="Total tax amount, null if none")
    shipping: Optional[float] = Field(description="Shipping or freight charge on its own line, null if none")
    total: float = Field(description="The total due as printed")
    document_note: Optional[str] = Field(description="Anything notable printed on the page, e.g. 'COPY' or 'PAID', else null")
    unreadable: list[str] = Field(description="Names of fields you could not read with confidence; empty if all clear")
