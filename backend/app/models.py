"""Tabel ERP, mengikuti ERD pada blueprint (Gambar V.1)."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

ZERO = Decimal("0")


def qty_col(**kw):
    return mapped_column(Numeric(18, 3), default=ZERO, **kw)


def money_col(**kw):
    return mapped_column(Numeric(18, 2), default=ZERO, **kw)


def number_col():
    return mapped_column(String(80), unique=True, index=True)


def fk(target: str, **kw):
    return mapped_column(ForeignKey(target), index=True, **kw)


# ---------- Data master ----------
class Counter(Base):
    __tablename__ = "counters"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[int] = mapped_column(default=0)


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(2), index=True)  # RM / SC / FG
    family: Mapped[str] = mapped_column(String(40), default="")
    kadar: Mapped[str] = mapped_column(String(10), default="")
    standard_weight: Mapped[Decimal] = qty_col()  # gram per satuan dasar
    base_uom: Mapped[str] = mapped_column(String(20))
    alt_uom: Mapped[str] = mapped_column(String(20), default="")
    standard_price: Mapped[Decimal] = money_col()  # RM/SC: harga beli; FG: ongkos pembuatan
    lead_time_days: Mapped[int] = mapped_column(default=0)
    min_stock: Mapped[Decimal] = qty_col()


class Location(Base):
    __tablename__ = "locations"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    location_type: Mapped[str] = mapped_column(String(30))


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    customer_type: Mapped[str] = mapped_column(String(30), default="RETAIL")
    payment_terms_days: Mapped[int] = mapped_column(default=0)
    credit_limit: Mapped[Decimal] = money_col()


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(60), default="")
    payment_terms_days: Mapped[int] = mapped_column(default=0)


class MetalPrice(Base):
    __tablename__ = "metal_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    kadar: Mapped[str] = mapped_column(String(10), index=True)
    valid_from: Mapped[date] = mapped_column(Date, index=True)
    price_per_gram: Mapped[Decimal] = money_col()


class Account(Base):
    __tablename__ = "gl_accounts"
    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    account_type: Mapped[str] = mapped_column(String(20))


class WorkCenter(Base):
    __tablename__ = "work_centers"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    hours_per_day: Mapped[Decimal] = qty_col()


class Routing(Base):
    __tablename__ = "routings"
    id: Mapped[int] = mapped_column(primary_key=True)
    family: Mapped[str] = mapped_column(String(40), index=True)
    seq: Mapped[int]
    name: Mapped[str] = mapped_column(String(120))
    work_center_id: Mapped[int] = fk("work_centers.id")
    minutes_per_unit: Mapped[Decimal] = qty_col()
    work_center: Mapped[WorkCenter] = relationship()


class Bom(Base):
    __tablename__ = "boms"
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="SEMENTARA")
    material: Mapped[Material] = relationship()
    lines: Mapped[list["BomLine"]] = relationship(cascade="all, delete-orphan", order_by="BomLine.id")


class BomLine(Base):
    __tablename__ = "bom_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    bom_id: Mapped[int] = fk("boms.id")
    component_id: Mapped[int] = fk("materials.id")
    quantity: Mapped[Decimal] = qty_col()
    component: Mapped[Material] = relationship()


# ---------- Persediaan ----------
class Lot(Base):
    __tablename__ = "lots"
    id: Mapped[int] = mapped_column(primary_key=True)
    lot_number: Mapped[str] = number_col()  # sekaligus isi barcode
    material_id: Mapped[int] = fk("materials.id")
    weight_per_unit: Mapped[Decimal] = qty_col()
    kadar: Mapped[str] = mapped_column(String(10), default="")
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=ZERO)
    alt_per_unit: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=ZERO)  # konversi UoM per lot
    source_type: Mapped[str] = mapped_column(String(10))  # AWAL / PO / SPK
    source_ref: Mapped[str] = mapped_column(String(80), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    material: Mapped[Material] = relationship()


class Stock(Base):
    __tablename__ = "stocks"
    __table_args__ = (UniqueConstraint("lot_id", "location_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    lot_id: Mapped[int] = fk("lots.id")
    location_id: Mapped[int] = fk("locations.id")
    quantity: Mapped[Decimal] = qty_col()
    lot: Mapped[Lot] = relationship()
    location: Mapped[Location] = relationship()


class Movement(Base):
    __tablename__ = "material_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(80), index=True)
    movement_type: Mapped[str] = mapped_column(String(30), index=True)
    lot_id: Mapped[int] = fk("lots.id")
    quantity: Mapped[Decimal] = qty_col()
    from_location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    to_location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    lot: Mapped[Lot] = relationship()
    from_location: Mapped[Location | None] = relationship(foreign_keys=[from_location_id])
    to_location: Mapped[Location | None] = relationship(foreign_keys=[to_location_id])


class Transfer(Base):
    __tablename__ = "transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    material_id: Mapped[int] = fk("materials.id")
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("lots.id"))
    quantity: Mapped[Decimal] = qty_col()
    from_location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    to_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    status: Mapped[str] = mapped_column(String(30), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    material: Mapped[Material] = relationship()
    lot: Mapped[Lot | None] = relationship()
    from_location: Mapped[Location | None] = relationship(foreign_keys=[from_location_id])
    to_location: Mapped[Location] = relationship(foreign_keys=[to_location_id])


class StockCount(Base):
    __tablename__ = "stock_counts"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    location_id: Mapped[int] = fk("locations.id")
    status: Mapped[str] = mapped_column(String(30), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    location: Mapped[Location] = relationship()
    lines: Mapped[list["StockCountLine"]] = relationship(cascade="all, delete-orphan")


class StockCountLine(Base):
    __tablename__ = "stock_count_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    count_id: Mapped[int] = fk("stock_counts.id")
    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id"))
    system_qty: Mapped[Decimal] = qty_col()
    counted_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    lot: Mapped[Lot] = relationship()


# ---------- Order to Cash ----------
class SalesOrder(Base):
    __tablename__ = "sales_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_number: Mapped[str | None] = mapped_column(String(80), unique=True)
    order_number: Mapped[str | None] = mapped_column(String(80), unique=True)
    customer_id: Mapped[int] = fk("customers.id")
    location_id: Mapped[int] = fk("locations.id")
    status: Mapped[str] = mapped_column(String(30), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    customer: Mapped[Customer] = relationship()
    location: Mapped[Location] = relationship()
    lines: Mapped[list["SalesLine"]] = relationship(cascade="all, delete-orphan", order_by="SalesLine.id")

    @property
    def number(self) -> str:
        return self.order_number or self.quotation_number or ""

    @property
    def total(self) -> Decimal:
        return sum((line.quantity * line.unit_price for line in self.lines), ZERO)


class SalesLine(Base):
    __tablename__ = "sales_order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = fk("sales_orders.id")
    material_id: Mapped[int] = fk("materials.id")
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("lots.id"))
    quantity: Mapped[Decimal] = qty_col()
    weight_gram: Mapped[Decimal] = qty_col()
    price_per_gram: Mapped[Decimal] = money_col()
    making_charge: Mapped[Decimal] = money_col()
    unit_price: Mapped[Decimal] = money_col()
    material: Mapped[Material] = relationship()
    lot: Mapped[Lot | None] = relationship()


class Delivery(Base):
    __tablename__ = "deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    order: Mapped[SalesOrder] = relationship()


class Billing(Base):
    __tablename__ = "billings"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    delivery_id: Mapped[int] = mapped_column(ForeignKey("deliveries.id"), unique=True)
    customer_id: Mapped[int] = fk("customers.id")
    subtotal: Mapped[Decimal] = money_col()
    tax: Mapped[Decimal] = money_col()
    total: Mapped[Decimal] = money_col()
    paid: Mapped[Decimal] = money_col()
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    delivery: Mapped[Delivery] = relationship()
    customer: Mapped[Customer] = relationship()


class IncomingPayment(Base):
    __tablename__ = "incoming_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    billing_id: Mapped[int] = fk("billings.id")
    amount: Mapped[Decimal] = money_col()
    method: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime)


# ---------- Plan to Produce ----------
class Forecast(Base):
    __tablename__ = "forecasts"
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = fk("materials.id")
    quantity: Mapped[Decimal] = qty_col()
    status: Mapped[str] = mapped_column(String(20), default="AKTIF")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    material: Mapped[Material] = relationship()


class Spk(Base):
    __tablename__ = "spk"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    material_id: Mapped[int] = fk("materials.id")
    quantity: Mapped[Decimal] = qty_col()
    status: Mapped[str] = mapped_column(String(30), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    finish_date: Mapped[date] = mapped_column(Date)
    ops_done: Mapped[int] = mapped_column(default=0)
    good_qty: Mapped[Decimal] = qty_col()
    scrap_qty: Mapped[Decimal] = qty_col()
    actual_weight: Mapped[Decimal] = qty_col()
    material_cost: Mapped[Decimal] = money_col()
    material_weight: Mapped[Decimal] = qty_col()
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    material: Mapped[Material] = relationship()


# ---------- Procure to Pay ----------
class PurchaseRequisition(Base):
    __tablename__ = "purchase_requisitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    material_id: Mapped[int] = fk("materials.id")
    quantity: Mapped[Decimal] = qty_col()
    source: Mapped[str] = mapped_column(String(10))  # MANUAL / MRP
    status: Mapped[str] = mapped_column(String(20), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    material: Mapped[Material] = relationship()


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    requisition_id: Mapped[int] = mapped_column(ForeignKey("purchase_requisitions.id"), unique=True)
    supplier_id: Mapped[int] = fk("suppliers.id")
    material_id: Mapped[int] = fk("materials.id")
    quantity: Mapped[Decimal] = qty_col()
    unit_price: Mapped[Decimal] = money_col()
    received_qty: Mapped[Decimal] = qty_col()
    invoiced_qty: Mapped[Decimal] = qty_col()
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    requisition: Mapped[PurchaseRequisition] = relationship()
    supplier: Mapped[Supplier] = relationship()
    material: Mapped[Material] = relationship()


class VendorInvoice(Base):
    __tablename__ = "vendor_invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    vendor_ref: Mapped[str] = mapped_column(String(80))
    po_id: Mapped[int] = fk("purchase_orders.id")
    quantity: Mapped[Decimal] = qty_col()
    unit_price: Mapped[Decimal] = money_col()
    amount: Mapped[Decimal] = money_col()
    paid: Mapped[Decimal] = money_col()
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), index=True)
    block_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    po: Mapped[PurchaseOrder] = relationship()


class OutgoingPayment(Base):
    __tablename__ = "outgoing_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    invoice_id: Mapped[int] = fk("vendor_invoices.id")
    amount: Mapped[Decimal] = money_col()
    created_at: Mapped[datetime] = mapped_column(DateTime)


# ---------- Akun ----------
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(200))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class LoginFailure(Base):
    """Percobaan login gagal. Disimpan di database karena server online bisa lebih dari satu."""
    __tablename__ = "login_failures"
    username: Mapped[str] = mapped_column(String(40), primary_key=True)
    count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)


# ---------- Record to Report ----------
class Journal(Base):
    __tablename__ = "journals"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = number_col()
    posted_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    business_area: Mapped[str] = mapped_column(String(40))
    ref_number: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str] = mapped_column(String(200))
    items: Mapped[list["JournalItem"]] = relationship(cascade="all, delete-orphan", order_by="JournalItem.id")


class JournalItem(Base):
    __tablename__ = "journal_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    journal_id: Mapped[int] = fk("journals.id")
    account_code: Mapped[str] = mapped_column(ForeignKey("gl_accounts.code"), index=True)
    debit: Mapped[Decimal] = money_col()
    credit: Mapped[Decimal] = money_col()
    account: Mapped[Account] = relationship()


class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    module: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(String(240))
    reference: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
