"""Bentuk data masukan API."""
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Qty = Field(gt=0, max_digits=15, decimal_places=3)
Money = Field(gt=0, max_digits=17, decimal_places=2)
Code = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
Name = Field(min_length=1, max_length=160)


class Allocation(BaseModel):
    lot_id: int
    location_id: int
    quantity: Decimal = Qty


class Allocations(BaseModel):
    allocations: list[Allocation] = Field(min_length=1)

    def rows(self) -> list[dict]:
        return [a.model_dump() for a in self.allocations]


class OrderLine(BaseModel):
    lot_number: str | None = None
    material_id: int | None = None
    quantity: Decimal = Qty


class OrderIn(BaseModel):
    mode: Literal["quotation", "order", "pos"]
    customer_id: int
    location_id: int
    note: str = Field(default="", max_length=500)
    payment_method: Literal["TUNAI", "TRANSFER", "KARTU", "KREDIT"] = "TUNAI"
    lines: list[OrderLine] = Field(min_length=1)


class BillingIn(BaseModel):
    tax_percent: Decimal = Field(ge=0, le=100)


class PaymentIn(BaseModel):
    amount: Decimal = Money
    method: Literal["TUNAI", "TRANSFER", "KARTU"] = "TRANSFER"


class BomLineIn(BaseModel):
    component_id: int
    quantity: Decimal = Qty


class BomIn(BaseModel):
    material_id: int
    lines: list[BomLineIn] = Field(min_length=1)


class FinalizeIn(BaseModel):
    sample_weight: Decimal | None = Field(default=None, gt=0)


class ForecastIn(BaseModel):
    material_id: int
    quantity: Decimal = Qty


class SpkIn(BaseModel):
    material_id: int
    quantity: Decimal = Qty
    start_date: date


class ScheduleIn(BaseModel):
    start_date: date


class OperationIn(BaseModel):
    good_qty: Decimal | None = None
    actual_weight: Decimal | None = Field(default=None, gt=0)


class LocationIn(BaseModel):
    location_id: int


class RequisitionIn(BaseModel):
    material_id: int
    quantity: Decimal = Qty
    note: str = Field(default="", max_length=500)


class Decision(BaseModel):
    approve: bool
    reason: str = Field(default="", max_length=300)


class PoIn(BaseModel):
    requisition_id: int
    supplier_id: int
    unit_price: Decimal = Money
    due_date: date


class ReceiptIn(BaseModel):
    quantity: Decimal = Qty
    alt_quantity: Decimal | None = Field(default=None, gt=0)
    location_id: int


class ReturnIn(BaseModel):
    lot_number: str
    location_id: int
    quantity: Decimal = Qty
    reason: str = Field(min_length=3, max_length=300)


class InvoiceIn(BaseModel):
    vendor_ref: str = Field(min_length=1, max_length=80)
    quantity: Decimal = Qty
    unit_price: Decimal = Money


class TransferIn(BaseModel):
    material_id: int
    quantity: Decimal = Qty
    to_location_id: int


class SendIn(BaseModel):
    lot_number: str
    from_location_id: int


class ScanIn(BaseModel):
    lot_number: str


class IssueIn(BaseModel):
    lot_number: str
    location_id: int
    quantity: Decimal = Qty
    reason: str = Field(min_length=3, max_length=300)


class CountIn(BaseModel):
    results: dict[int, Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=3)]]


class MaterialIn(BaseModel):
    code: str = Code
    name: str = Name
    category: Literal["RM", "SC", "FG"]
    family: str = Field(default="", max_length=40)
    kadar: str = Field(default="", max_length=10)
    standard_weight: Decimal = Field(default=Decimal("0"), ge=0)
    base_uom: str = Field(min_length=1, max_length=20)
    alt_uom: str = Field(default="", max_length=20)
    standard_price: Decimal = Field(default=Decimal("0"), ge=0)
    lead_time_days: int = Field(default=0, ge=0, le=365)
    min_stock: Decimal = Field(default=Decimal("0"), ge=0)


class CsvIn(BaseModel):
    csv: str = Field(min_length=1, max_length=2_000_000)


class CustomerIn(BaseModel):
    code: str = Code
    name: str = Name
    customer_type: Literal["RETAIL", "TOKO", "KORPORAT"] = "RETAIL"
    payment_terms_days: int = Field(default=0, ge=0, le=365)
    credit_limit: Decimal = Field(default=Decimal("0"), ge=0)


class SupplierIn(BaseModel):
    code: str = Code
    name: str = Name
    category: str = Field(default="", max_length=60)
    payment_terms_days: int = Field(default=0, ge=0, le=365)


class MetalPriceIn(BaseModel):
    kadar: str = Field(min_length=1, max_length=10)
    price_per_gram: Decimal = Money


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class PasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)
