"""Order to Cash: harga, quotation, sales order, pengiriman, billing, pembayaran."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    ZERO, Billing, Customer, Delivery, IncomingPayment, Location, Lot, Material, MetalPrice,
    SalesLine, SalesOrder, Stock,
)
from .core import (
    AR, CASH, COGS, INVENTORY, REVENUE, TAX_OUT, available, check_allocations, fail, find_lot, fmt,
    get, log, lot_on_hand, move, next_number, now, post_journal, reserved, rupiah,
)

DEFAULT_TAX_PERCENT = Decimal("1.1")
OPEN_STATUSES = ("SIAP_KIRIM", "MENUNGGU_STOK", "DIKIRIM")


def metal_price(s: Session, kadar: str) -> Decimal:
    price = s.scalar(select(MetalPrice.price_per_gram)
                     .where(MetalPrice.kadar == kadar, MetalPrice.valid_from <= now(s).date())
                     .order_by(MetalPrice.valid_from.desc(), MetalPrice.id.desc()).limit(1))
    if price is None:
        fail(f"Harga logam kadar {kadar or '-'} belum diisi Finance.")
    return price


def price_of(s: Session, material: Material, lot: Lot | None = None) -> dict:
    """Harga = berat aktual x harga logam sesuai kadar + ongkos pembuatan."""
    if material.category != "FG":
        fail(f"{material.name} bukan barang jadi sehingga tidak dapat dijual.")
    weight = lot.weight_per_unit if lot else material.standard_weight
    per_gram = metal_price(s, lot.kadar if lot else material.kadar)
    return {"weight_gram": weight, "price_per_gram": per_gram, "making_charge": material.standard_price,
            "unit_price": rupiah(weight * per_gram + material.standard_price)}


def receivable(s: Session, customer_id: int) -> Decimal:
    return Decimal(s.scalar(select(func.sum(Billing.total - Billing.paid))
                            .where(Billing.customer_id == customer_id)) or 0)


def exposure(s: Session, customer_id: int, exclude_order: int = 0) -> Decimal:
    """Piutang terbuka ditambah pesanan yang belum ditagih."""
    orders = s.scalars(select(SalesOrder).where(
        SalesOrder.customer_id == customer_id, SalesOrder.id != exclude_order,
        SalesOrder.status.in_(OPEN_STATUSES))).all()
    return receivable(s, customer_id) + sum((o.total for o in orders), ZERO)


def allocate(s: Session, order: SalesOrder) -> bool:
    """Availability check semua lokasi. Stok kurang -> pesanan menjadi demand MRP."""
    by_material: dict[int, Decimal] = defaultdict(lambda: ZERO)
    by_lot: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for line in order.lines:
        by_material[line.material_id] += line.quantity
        if line.lot_id:
            by_lot[line.lot_id] += line.quantity
    ready = all(available(s, m) >= q for m, q in by_material.items()) and all(
        lot_on_hand(s, lot) - reserved(s, lot_id=lot) >= q for lot, q in by_lot.items())
    if not ready:
        for line in order.lines:
            line.lot = None  # barang akan dipenuhi dari lot mana pun yang tersedia
    order.status = "SIAP_KIRIM" if ready else "MENUNGGU_STOK"
    s.flush()
    return ready


def recheck_orders(s: Session) -> None:
    """Dipanggil setelah stok barang jadi berubah: pesanan tertua dipenuhi lebih dulu."""
    ready = s.scalars(select(SalesOrder).where(SalesOrder.status == "SIAP_KIRIM")
                      .order_by(SalesOrder.id.desc())).all()
    for order in ready:  # stok bisa berkurang karena opname; pesanan terbaru yang mengalah
        if any(available(s, x.material_id) < 0 or
               (x.lot_id and lot_on_hand(s, x.lot_id) < reserved(s, lot_id=x.lot_id)) for x in order.lines):
            for line in order.lines:
                line.lot = None
            order.status = "MENUNGGU_STOK"
            s.flush()
            log(s, "Sales", f"{order.number} kembali menunggu stok karena stok berkurang", order.number)
    waiting = s.scalars(select(SalesOrder).where(SalesOrder.status == "MENUNGGU_STOK")
                        .order_by(SalesOrder.id)).all()
    for order in waiting:
        if allocate(s, order):
            log(s, "Sales", f"{order.number} siap dikirim karena stok sudah tersedia", order.number)


def create_order(s: Session, customer_id: int, location_id: int, lines: list[dict],
                 mode: str = "order", note: str = "") -> SalesOrder:
    customer = get(s, Customer, customer_id, "Customer")
    location = get(s, Location, location_id, "Lokasi")
    if location.location_type in ("GUDANG", "PRODUKSI"):
        fail("Pilih toko, cabang, atau event sebagai lokasi penjualan.", 422)
    items = []
    for line in lines:
        lot = find_lot(s, line["lot_number"]) if line.get("lot_number") else None
        material = lot.material if lot else get(s, Material, line.get("material_id"), "Produk")
        quantity = Decimal(str(line["quantity"]))
        if quantity != quantity.to_integral_value():
            fail(f"Jumlah {material.name} harus bilangan bulat.", 422)
        items.append(SalesLine(material=material, lot=lot, quantity=quantity, **price_of(s, material, lot)))
    order = SalesOrder(customer=customer, location=location, status="QUOTATION", note=note,
                       lines=items, created_at=now(s))
    if mode == "quotation":
        order.quotation_number = next_number(s, "QT")
    s.add(order)
    s.flush()
    if mode == "quotation":
        log(s, "Sales", f"Quotation {order.number} dibuat untuk {customer.name}", order.number)
    else:
        confirm_order(s, order)
    return order


def confirm_order(s: Session, order: SalesOrder) -> None:
    if order.status != "QUOTATION":
        fail("Hanya quotation yang dapat dijadikan Sales Order.")
    limit = order.customer.credit_limit
    if limit > 0:
        used = exposure(s, order.customer_id, order.id)
        if used + order.total > limit:
            fail(f"Batas kredit {order.customer.name} terlampaui: terpakai Rp {fmt(used)}, "
                 f"pesanan Rp {fmt(order.total)}, batas Rp {fmt(limit)}.")
    order.order_number = next_number(s, "SO")
    ready = allocate(s, order)
    result = "stok tersedia, siap dikirim" if ready else "stok kurang, diteruskan ke PPIC"
    log(s, "Sales", f"{order.number} ({order.customer.name}): {result}", order.number)


def cancel_order(s: Session, order: SalesOrder) -> None:
    if order.status not in ("QUOTATION", "SIAP_KIRIM", "MENUNGGU_STOK"):
        fail("Pesanan yang sudah dikirim tidak dapat dibatalkan.")
    order.status = "BATAL"
    s.flush()
    log(s, "Sales", f"{order.number} dibatalkan", order.number)
    recheck_orders(s)


def order_needs(order: SalesOrder) -> dict[int, Decimal]:
    needs: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for line in order.lines:
        needs[line.material_id] += line.quantity
    return dict(needs)


def deliver(s: Session, order: SalesOrder, allocations: list[dict]) -> Delivery:
    """Picking dengan scan, lalu post goods issue: stok turun dan jurnal HPP terbentuk."""
    if order.status != "SIAP_KIRIM":
        fail("Hanya pesanan berstatus siap kirim yang dapat dikirim.")
    rows = check_allocations(s, allocations, order_needs(order))
    picked: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for lot, _, quantity in rows:
        picked[lot.id] += quantity
    promised: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for line in order.lines:
        if line.lot_id:
            promised[line.lot_id] += line.quantity
    for lot_id, quantity in promised.items():
        if picked[lot_id] < quantity:
            lot = get(s, Lot, lot_id, "Lot")
            fail(f"Barcode salah: pesanan meminta {lot.lot_number} sebanyak {fmt(quantity)}.")
    for lot_id, quantity in picked.items():
        if quantity > lot_on_hand(s, lot_id) - reserved(s, lot_id=lot_id, exclude_order=order.id):
            fail(f"Lot {get(s, Lot, lot_id, 'Lot').lot_number} sudah dijanjikan ke pesanan lain.")
    delivery = Delivery(number=next_number(s, "DO"), order=order, created_at=now(s))
    s.add(delivery)
    cost = ZERO
    for lot, location_id, quantity in rows:
        move(s, delivery.number, "PENGIRIMAN", lot, quantity, source=location_id, note=order.number)
        cost += quantity * lot.unit_cost
    order.status = "DIKIRIM"
    post_journal(s, delivery.number, f"HPP pengiriman {order.number}",
                 [(COGS, cost, 0), (INVENTORY["FG"], 0, cost)], order.location.code)
    log(s, "Sales", f"{order.number} dikirim dengan {delivery.number}", order.number)
    s.flush()
    return delivery


def create_billing(s: Session, delivery: Delivery, tax_percent: Decimal = DEFAULT_TAX_PERCENT) -> Billing:
    order = delivery.order
    if order.status != "DIKIRIM":
        fail("Pengiriman ini sudah ditagih.")
    subtotal = rupiah(order.total)
    tax = rupiah(subtotal * tax_percent / 100)
    billing = Billing(
        number=next_number(s, "INV"), delivery=delivery, customer=order.customer, subtotal=subtotal,
        tax=tax, total=subtotal + tax, paid=ZERO, status="TERBUKA", created_at=now(s),
        due_date=now(s).date() + timedelta(days=order.customer.payment_terms_days))
    s.add(billing)
    order.status = "DITAGIH"
    post_journal(s, billing.number, f"Penjualan {order.number}",
                 [(AR, billing.total, 0), (REVENUE, 0, subtotal), (TAX_OUT, 0, tax)], order.location.code)
    log(s, "Finance", f"Invoice {billing.number} terbit untuk {order.customer.name}", billing.number)
    s.flush()
    return billing


def receive_payment(s: Session, billing: Billing, amount: Decimal, method: str) -> IncomingPayment:
    open_amount = billing.total - billing.paid
    if amount > open_amount:
        fail(f"Pembayaran melebihi sisa tagihan Rp {fmt(open_amount)}.")
    payment = IncomingPayment(number=next_number(s, "BKM"), billing_id=billing.id, amount=amount,
                              method=method, created_at=now(s))
    s.add(payment)
    billing.paid += amount
    order = billing.delivery.order
    if billing.paid == billing.total:
        billing.status = order.status = "LUNAS"
    post_journal(s, payment.number, f"Pembayaran {billing.number}",
                 [(CASH, amount, 0), (AR, 0, amount)], order.location.code)
    log(s, "Finance", f"{billing.number} menerima pembayaran Rp {fmt(amount)}", billing.number)
    s.flush()
    return payment


def direct_sale(s: Session, customer_id: int, location_id: int, lines: list[dict],
                method: str, tax_percent: Decimal = DEFAULT_TAX_PERCENT) -> Billing:
    """Kasir toko/cabang/event: SO, pengiriman, billing, dan pembayaran dalam satu transaksi."""
    if any(not line.get("lot_number") for line in lines):
        fail("Penjualan langsung wajib memakai barcode barang.", 422)
    order = create_order(s, customer_id, location_id, lines)
    if order.status != "SIAP_KIRIM":
        fail("Sebagian barang tidak tersedia atau sudah dijanjikan ke pesanan lain.")
    for line in order.lines:
        here = s.scalar(select(Stock.quantity).where(
            Stock.lot_id == line.lot_id, Stock.location_id == location_id)) or ZERO
        if here < line.quantity:
            fail(f"{line.lot.lot_number} tidak tersedia di {order.location.name} (stok {fmt(here)}).")
    delivery = deliver(s, order, [
        {"lot_id": line.lot_id, "location_id": location_id, "quantity": line.quantity} for line in order.lines])
    billing = create_billing(s, delivery, tax_percent)
    if method != "KREDIT":
        receive_payment(s, billing, billing.total, method)
    return billing
