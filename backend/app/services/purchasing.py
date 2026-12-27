"""Procure to Pay: PR, PO, goods receipt, retur, three-way match, dan pembayaran vendor."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    ZERO, Location, Lot, Material, OutgoingPayment, PurchaseOrder, PurchaseRequisition, Supplier, VendorInvoice,
)
from .core import (
    AP, CASH, GRIR, INVENTORY, PRICE_DIFF, fail, fmt, get, log, move, next_number, now, post_journal, rupiah,
)

PO_APPROVAL_LIMIT = Decimal("100000000")  # PO di atas nilai ini wajib dirilis Manager
PRICE_TOLERANCE = Decimal("0.02")


def create_requisition(s: Session, material_id: int, quantity: Decimal, note: str = "",
                       source: str = "MANUAL") -> PurchaseRequisition:
    material = get(s, Material, material_id, "Material")
    if material.category == "FG":
        fail("Barang jadi dipenuhi lewat SPK, bukan pembelian.", 422)
    pr = PurchaseRequisition(number=next_number(s, "PR"), material=material, quantity=quantity,
                             source=source, status="DIAJUKAN", note=note, created_at=now(s))
    s.add(pr)
    s.flush()
    log(s, "Procurement", f"{pr.number} diajukan: {material.name} {fmt(quantity)} {material.base_uom}", pr.number)
    return pr


def decide_requisition(s: Session, pr: PurchaseRequisition, approve: bool, reason: str = "") -> None:
    if pr.status != "DIAJUKAN":
        fail("PR ini sudah diputuskan.")
    if not approve and not reason.strip():
        fail("Isi alasan penolakan.", 422)
    pr.status = "DISETUJUI" if approve else "DITOLAK"
    if not approve:
        pr.note = f"{pr.note} | Ditolak: {reason}".strip(" |")
    log(s, "Procurement", f"{pr.number} {'disetujui' if approve else 'ditolak'}", pr.number)


def create_po(s: Session, pr: PurchaseRequisition, supplier_id: int, unit_price: Decimal,
              due_date: date) -> PurchaseOrder:
    if pr.status != "DISETUJUI":
        fail("PO hanya dapat dibuat dari PR yang disetujui.")
    supplier = get(s, Supplier, supplier_id, "Vendor")
    if due_date < now(s).date():
        fail("Tenggat kirim tidak boleh sebelum hari ini.", 422)
    needs_release = pr.quantity * unit_price > PO_APPROVAL_LIMIT
    po = PurchaseOrder(number=next_number(s, "PO"), requisition=pr, supplier=supplier, material=pr.material,
                       quantity=pr.quantity, unit_price=unit_price, received_qty=ZERO, invoiced_qty=ZERO,
                       due_date=due_date, status="MENUNGGU_RILIS" if needs_release else "DIRILIS",
                       created_at=now(s))
    pr.status = "MENJADI_PO"
    s.add(po)
    s.flush()
    log(s, "Procurement", f"{po.number} dibuat untuk {supplier.name}", po.number)
    return po


def release_po(s: Session, po: PurchaseOrder) -> None:
    if po.status != "MENUNGGU_RILIS":
        fail("PO ini tidak menunggu rilis.")
    po.status = "DIRILIS"
    log(s, "Procurement", f"{po.number} dirilis Manager dan dikirim ke vendor", po.number)


def receive_goods(s: Session, po: PurchaseOrder, quantity: Decimal, location_id: int,
                  alt_quantity: Decimal | None = None) -> Lot:
    """Goods receipt: nomor lot/barcode dibuat otomatis, stok bertambah."""
    if po.status != "DIRILIS":
        fail("PO belum dirilis atau sudah diterima penuh.")
    remaining = po.quantity - po.received_qty
    if quantity > remaining:
        fail(f"Sisa PO hanya {fmt(remaining)} {po.material.base_uom}.")
    if po.material.alt_uom and not alt_quantity:
        fail(f"Isi juga jumlah dalam {po.material.alt_uom}.", 422)
    location = get(s, Location, location_id, "Lokasi")
    reference = next_number(s, "GR")
    lot = Lot(lot_number=f"{po.material.code}-{reference[3:]}", material=po.material,
              weight_per_unit=po.material.standard_weight, kadar=po.material.kadar, unit_cost=po.unit_price,
              alt_per_unit=alt_quantity / quantity if alt_quantity else ZERO, source_type="PO",
              source_ref=po.number, created_at=now(s))
    s.add(lot)
    s.flush()
    move(s, reference, "TERIMA_PO", lot, quantity, target=location.id, note=po.number)
    po.received_qty += quantity
    if po.received_qty == po.quantity:
        po.status = "DITERIMA"
    value = quantity * po.unit_price
    post_journal(s, reference, f"Penerimaan {po.number}",
                 [(INVENTORY[po.material.category], value, 0), (GRIR, 0, value)])
    log(s, "Inventory", f"{po.number} diterima {fmt(quantity)} {po.material.base_uom}, lot {lot.lot_number}",
        po.number)
    return lot


def return_goods(s: Session, po: PurchaseOrder, lot: Lot, location_id: int, quantity: Decimal, reason: str) -> None:
    if lot.source_ref != po.number:
        fail(f"Lot {lot.lot_number} bukan berasal dari {po.number}.")
    if quantity > po.received_qty - po.invoiced_qty:
        fail("Barang yang sudah difakturkan tidak dapat diretur di sini.")
    reference = next_number(s, "RTV")
    move(s, reference, "RETUR_VENDOR", lot, quantity, source=location_id, note=f"{po.number}: {reason}")
    po.received_qty -= quantity
    po.status = "DIRILIS"  # menunggu barang pengganti
    value = quantity * lot.unit_cost
    post_journal(s, reference, f"Retur {po.number}",
                 [(GRIR, value, 0), (INVENTORY[lot.material.category], 0, value)])
    log(s, "Procurement", f"{po.number}: retur {fmt(quantity)} {lot.material.base_uom} ke vendor", po.number)


def match_problem(po: PurchaseOrder, quantity: Decimal, unit_price: Decimal) -> str:
    """Three-way match PO - goods receipt - faktur."""
    problems = []
    billable = po.received_qty - po.invoiced_qty
    if quantity > billable:
        problems.append(f"jumlah faktur {fmt(quantity)} melebihi barang diterima {fmt(billable)}")
    if abs(unit_price - po.unit_price) > po.unit_price * PRICE_TOLERANCE:
        problems.append(f"harga faktur Rp {fmt(unit_price)} berbeda dari PO Rp {fmt(po.unit_price)}")
    return "; ".join(problems)


def post_invoice(s: Session, invoice: VendorInvoice) -> None:
    po = invoice.po
    expected = rupiah(invoice.quantity * po.unit_price)
    difference = invoice.amount - expected
    po.invoiced_qty += invoice.quantity
    invoice.status = "TERBUKA"
    post_journal(s, invoice.number, f"Faktur {invoice.vendor_ref} untuk {po.number}", [
        (GRIR, expected, 0), (PRICE_DIFF, max(difference, ZERO), max(-difference, ZERO)),
        (AP, 0, invoice.amount)])


def create_invoice(s: Session, po: PurchaseOrder, vendor_ref: str, quantity: Decimal,
                   unit_price: Decimal) -> VendorInvoice:
    if po.status == "MENUNGGU_RILIS":
        fail("PO belum dirilis.")
    others = s.scalars(select(VendorInvoice).where(VendorInvoice.status != "DITOLAK")).all()
    if any(x.po_id == po.id and x.status == "DIBLOKIR" for x in others):
        fail(f"{po.number} masih punya faktur yang diblokir. Tunggu keputusan Manager.")
    if any(x.po.supplier_id == po.supplier_id and x.vendor_ref.upper() == vendor_ref.strip().upper() for x in others):
        fail(f"Faktur {vendor_ref} dari {po.supplier.name} sudah pernah dicatat.")
    problem = match_problem(po, quantity, unit_price)
    invoice = VendorInvoice(
        number=next_number(s, "FV"), vendor_ref=vendor_ref, po=po, quantity=quantity, unit_price=unit_price,
        amount=rupiah(quantity * unit_price), paid=ZERO, status="DIBLOKIR", block_reason=problem,
        due_date=now(s).date() + timedelta(days=po.supplier.payment_terms_days), created_at=now(s))
    s.add(invoice)
    s.flush()
    if not problem:
        post_invoice(s, invoice)
    log(s, "Finance", f"Faktur {vendor_ref} {'diblokir: ' + problem if problem else 'cocok, hutang tercatat'}"[:240],
        po.number)
    return invoice


def decide_invoice(s: Session, invoice: VendorInvoice, approve: bool) -> None:
    if invoice.status != "DIBLOKIR":
        fail("Faktur ini tidak diblokir.")
    if approve:
        if invoice.quantity > invoice.po.received_qty - invoice.po.invoiced_qty:
            fail("Jumlah faktur masih melebihi barang yang diterima. Tunggu penerimaan atau tolak faktur.")
        post_invoice(s, invoice)
    else:
        invoice.status = "DITOLAK"
    log(s, "Finance", f"Faktur {invoice.vendor_ref} {'disetujui' if approve else 'ditolak'} Manager", invoice.po.number)


def pay_invoice(s: Session, invoice: VendorInvoice, amount: Decimal) -> OutgoingPayment:
    if invoice.status != "TERBUKA":
        fail("Hanya faktur terbuka yang dapat dibayar.")
    open_amount = invoice.amount - invoice.paid
    if amount > open_amount:
        fail(f"Pembayaran melebihi sisa hutang Rp {fmt(open_amount)}.")
    payment = OutgoingPayment(number=next_number(s, "BKK"), invoice_id=invoice.id, amount=amount, created_at=now(s))
    s.add(payment)
    invoice.paid += amount
    if invoice.paid == invoice.amount:
        invoice.status = "LUNAS"
    post_journal(s, payment.number, f"Pembayaran {invoice.number}", [(AP, amount, 0), (CASH, 0, amount)])
    log(s, "Finance", f"{invoice.number} dibayar Rp {fmt(amount)}", invoice.po.number)
    return payment
