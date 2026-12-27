"""Dashboard, daftar tugas per peran, dan penelusuran dokumen."""
from datetime import date, datetime, time

from fastapi import APIRouter
from sqlalchemy import func, select

from ..deps import ROLES, Db
from ..models import (
    Activity, Billing, Bom, Delivery, IncomingPayment, Journal, Lot, Material, Movement, OutgoingPayment,
    PurchaseOrder, PurchaseRequisition, SalesOrder, Spk, StockCount, Transfer, VendorInvoice,
)
from ..services.core import available, fail, now

router = APIRouter(prefix="/api", tags=["Ringkasan"])


@router.get("/roles")
def roles():
    return [{"code": k, "name": v} for k, v in ROLES.items()]


def month_start(day: date, back: int = 0) -> date:
    index = day.year * 12 + day.month - 1 - back
    return date(index // 12, index % 12 + 1, 1)


@router.get("/tasks")
def tasks(s: Db):
    """Pekerjaan yang menunggu tiap peran, dihitung dari status dokumen."""
    def count(model, *where) -> int:
        return s.scalar(select(func.count()).select_from(model).where(*where)) or 0

    no_bom = count(Material, Material.category == "FG",
                   Material.id.not_in(select(Bom.material_id).where(Bom.status == "FINAL")))
    items = [
        ("SALES", "Sales", "orders", "Quotation menunggu konfirmasi", count(SalesOrder, SalesOrder.status == "QUOTATION")),
        ("SALES", "Inventory", "transfers", "Transfer menunggu diterima", count(Transfer, Transfer.status == "DALAM_PERJALANAN")),
        ("RND", "Production", "bom", "Produk tanpa BOM final", no_bom),
        ("PPIC", "Production", "mrp", "Pesanan menunggu stok, jalankan MRP", count(SalesOrder, SalesOrder.status == "MENUNGGU_STOK")),
        ("PPIC", "Production", "spk", "Planned order menunggu rilis", count(Spk, Spk.status == "DIRENCANAKAN")),
        ("MANAGER", "Procurement", "pr", "PR menunggu persetujuan", count(PurchaseRequisition, PurchaseRequisition.status == "DIAJUKAN")),
        ("MANAGER", "Procurement", "po", "PO menunggu rilis", count(PurchaseOrder, PurchaseOrder.status == "MENUNGGU_RILIS")),
        ("MANAGER", "Finance", "payables", "Faktur vendor diblokir", count(VendorInvoice, VendorInvoice.status == "DIBLOKIR")),
        ("MANAGER", "Inventory", "counts", "Selisih opname menunggu persetujuan", count(StockCount, StockCount.status == "MENUNGGU_PERSETUJUAN")),
        ("PURCHASING", "Procurement", "pr", "PR disetujui, buatkan PO", count(PurchaseRequisition, PurchaseRequisition.status == "DISETUJUI")),
        ("GUDANG", "Procurement", "po", "PO menunggu barang datang", count(PurchaseOrder, PurchaseOrder.status == "DIRILIS")),
        ("GUDANG", "Production", "spk", "SPK menunggu material", count(Spk, Spk.status == "DIRILIS")),
        ("GUDANG", "Production", "spk", "Hasil produksi menunggu diterima", count(Spk, Spk.status == "MENUNGGU_TERIMA")),
        ("GUDANG", "Sales", "shipping", "Pesanan siap dikirim", count(SalesOrder, SalesOrder.status == "SIAP_KIRIM")),
        ("GUDANG", "Inventory", "transfers", "Permintaan transfer menunggu dikirim", count(Transfer, Transfer.status == "DIMINTA")),
        ("GUDANG", "Inventory", "counts", "Opname belum selesai dihitung", count(StockCount, StockCount.status == "DIHITUNG")),
        ("PRODUKSI", "Production", "spk", "SPK sedang dikerjakan", count(Spk, Spk.status == "DIKERJAKAN")),
        ("FINANCE", "Finance", "receivables", "Pengiriman belum ditagih", count(SalesOrder, SalesOrder.status == "DIKIRIM")),
        ("FINANCE", "Finance", "receivables", "Invoice jatuh tempo", count(Billing, Billing.status == "TERBUKA", Billing.due_date < now(s).date())),
        ("FINANCE", "Finance", "payables", "Penerimaan belum difakturkan", count(
            PurchaseOrder, PurchaseOrder.received_qty > PurchaseOrder.invoiced_qty,
            PurchaseOrder.id.not_in(select(VendorInvoice.po_id).where(VendorInvoice.status == "DIBLOKIR")))),
        ("FINANCE", "Finance", "payables", "Hutang vendor belum dibayar", count(VendorInvoice, VendorInvoice.status == "TERBUKA")),
    ]
    return [{"role": r, "role_name": ROLES[r], "module": m, "tab": t, "label": label, "count": n}
            for r, m, t, label, n in items if n]


@router.get("/dashboard")
def dashboard(s: Db):
    today = now(s).date()
    months = [month_start(today, i) for i in range(5, -1, -1)]
    billings = s.scalars(select(Billing).where(Billing.created_at >= datetime.combine(months[0], time()))).all()
    monthly = {m.strftime("%Y-%m"): 0.0 for m in months}
    by_location: dict[str, float] = {}
    this_month = today.strftime("%Y-%m")
    for b in billings:
        key = b.created_at.strftime("%Y-%m")
        monthly[key] = monthly.get(key, 0.0) + float(b.subtotal)
        if key == this_month:
            name = b.delivery.order.location.name
            by_location[name] = by_location.get(name, 0.0) + float(b.subtotal)
    open_billings = s.scalars(select(Billing).where(Billing.status == "TERBUKA")).all()
    open_orders = s.scalars(select(SalesOrder).where(
        SalesOrder.status.in_(("SIAP_KIRIM", "MENUNGGU_STOK", "DIKIRIM")))).all()
    spk = s.scalars(select(Spk).where(Spk.status.not_in(("SELESAI", "BATAL")))).all()
    low = []
    for m in s.scalars(select(Material).where(Material.min_stock > 0)):
        free = available(s, m.id)
        if free < m.min_stock:
            low.append({"name": m.name, "stock": float(free), "min_stock": float(m.min_stock), "uom": m.base_uom})
    activities = s.scalars(select(Activity).order_by(Activity.created_at.desc(), Activity.id.desc()).limit(12))
    return {
        "monthly": [{"month": k, "revenue": round(v / 1e6, 1)} for k, v in monthly.items()],
        "revenue": monthly[this_month], "previous_revenue": monthly[month_start(today, 1).strftime("%Y-%m")],
        "receivable": float(sum(b.total - b.paid for b in open_billings)),
        "overdue": float(sum(b.total - b.paid for b in open_billings if b.due_date < today)),
        "open_orders": len(open_orders), "open_orders_value": float(sum(o.total for o in open_orders)),
        "waiting_stock": sum(o.status == "MENUNGGU_STOK" for o in open_orders),
        "active_spk": len(spk), "late_spk": sum(x.finish_date < today for x in spk),
        "by_location": [{"name": k, "revenue": v} for k, v in sorted(by_location.items(), key=lambda x: -x[1])],
        "low_stock": low,
        "activities": [{"id": a.id, "role": ROLES.get(a.role, a.role), "module": a.module, "text": a.text,
                        "reference": a.reference, "created_at": a.created_at} for a in activities]}


@router.get("/trace/{code}")
def trace(code: str, s: Db):
    """Telusuri dokumen: SO sampai pembayaran, PR sampai pembayaran vendor, atau lot sampai asalnya."""
    code = code.strip().upper()
    steps: list[dict] = []

    def step(kind: str, number: str, when, text: str) -> None:
        steps.append({"kind": kind, "number": number, "at": when, "text": text})

    def one(query):
        return s.scalar(query)

    # Dokumen turunan diarahkan ke dokumen induknya.
    delivery = one(select(Delivery).where(Delivery.number == code))
    payment = one(select(IncomingPayment).where(IncomingPayment.number == code))
    billing = (s.get(Billing, payment.billing_id) if payment else None) or one(select(Billing).where(Billing.number == code))
    delivery = billing.delivery if billing else delivery
    order = delivery.order if delivery else one(select(SalesOrder).where(
        (SalesOrder.order_number == code) | (SalesOrder.quotation_number == code)))
    outgoing = one(select(OutgoingPayment).where(OutgoingPayment.number == code))
    invoice = (s.get(VendorInvoice, outgoing.invoice_id) if outgoing else None) or one(
        select(VendorInvoice).where((VendorInvoice.number == code) | (func.upper(VendorInvoice.vendor_ref) == code)))
    pr = one(select(PurchaseRequisition).where(PurchaseRequisition.number == code))
    po = invoice.po if invoice else one(select(PurchaseOrder).where(
        PurchaseOrder.requisition_id == pr.id if pr else PurchaseOrder.number == code))
    spk = one(select(Spk).where(Spk.number == code))
    lot = one(select(Lot).where(func.upper(Lot.lot_number) == code))
    refs = {code}

    def lot_history(item: Lot) -> None:
        for m in s.scalars(select(Movement).where(Movement.lot_id == item.id).order_by(Movement.id)):
            route = " → ".join(x.name for x in (m.from_location, m.to_location) if x)
            step(m.movement_type, m.reference, m.created_at,
                 f"{item.lot_number}: {float(m.quantity):g} {item.material.base_uom}, {route} {m.note}".strip())

    if order:
        title = f"{order.number} · {order.customer.name} · {order.location.name}"
        step("PESANAN", order.number, order.created_at, "; ".join(
            f"{x.material.name} × {float(x.quantity):g}" for x in order.lines))
        delivery = one(select(Delivery).where(Delivery.order_id == order.id))
        if delivery:
            refs.add(delivery.number)
            for m in s.scalars(select(Movement).where(Movement.reference == delivery.number)):
                step("PENGIRIMAN", delivery.number, m.created_at, f"{m.lot.material.name}, lot {m.lot.lot_number}, "
                     f"asal {m.lot.source_ref or 'saldo awal'}")
            billing = one(select(Billing).where(Billing.delivery_id == delivery.id))
            if billing:
                refs.add(billing.number)
                step("INVOICE", billing.number, billing.created_at, f"Rp {float(billing.total):,.0f}".replace(",", "."))
                for p in s.scalars(select(IncomingPayment).where(IncomingPayment.billing_id == billing.id)):
                    refs.add(p.number)
                    step("PEMBAYARAN", p.number, p.created_at, f"{p.method} Rp {float(p.amount):,.0f}".replace(",", "."))
    elif po or pr:
        pr = pr or po.requisition
        title = f"{(po or pr).number} · {pr.material.name}"
        step("PR", pr.number, pr.created_at, f"{float(pr.quantity):g} {pr.material.base_uom}, sumber {pr.source}, {pr.status}")
        if po:
            step("PO", po.number, po.created_at, f"{po.supplier.name}, tenggat {po.due_date:%d/%m/%Y}, {po.status}")
            for item in s.scalars(select(Lot).where(Lot.source_ref == po.number)):
                refs.update(s.scalars(select(Movement.reference).where(
                    Movement.lot_id == item.id, Movement.movement_type.in_(("TERIMA_PO", "RETUR_VENDOR")))))
                lot_history(item)
            for inv in s.scalars(select(VendorInvoice).where(VendorInvoice.po_id == po.id)):
                refs.add(inv.number)
                step("FAKTUR", inv.number, inv.created_at, f"{inv.vendor_ref}, {inv.status} {inv.block_reason}".strip())
                for p in s.scalars(select(OutgoingPayment).where(OutgoingPayment.invoice_id == inv.id)):
                    refs.add(p.number)
                    step("BAYAR VENDOR", p.number, p.created_at, f"Rp {float(p.amount):,.0f}".replace(",", "."))
    elif spk:
        title = f"{spk.number} · {spk.material.name} × {float(spk.quantity):g}"
        step("SPK", spk.number, spk.created_at, f"Status {spk.status}")
        for m in s.scalars(select(Movement).where(Movement.reference == spk.number, Movement.movement_type == "KELUAR_SPK")):
            step("MATERIAL", spk.number, m.created_at, f"{m.lot.material.name} {float(m.quantity):g} "
                 f"{m.lot.material.base_uom}, lot {m.lot.lot_number}")
        if lot:
            lot_history(lot)
    elif lot:
        title = f"{lot.lot_number} · {lot.material.name}"
        step("ASAL", lot.source_ref or "SALDO AWAL", lot.created_at, f"Sumber {lot.source_type}")
        lot_history(lot)
    elif moves := s.scalars(select(Movement).where(Movement.reference == code).order_by(Movement.id)).all():
        title = code  # penerimaan, retur, transfer, pengeluaran, atau opname
        for m in moves:
            route = " → ".join(x.name for x in (m.from_location, m.to_location) if x)
            step(m.movement_type, m.lot.lot_number, m.created_at,
                 f"{m.lot.material.name} {float(m.quantity):g} {m.lot.material.base_uom}, {route} {m.note}".strip())
    elif material := one(select(Material).where(func.upper(Material.code) == code)):
        title = f"{material.code} · {material.name}"
        for item in s.scalars(select(Lot).where(Lot.material_id == material.id).order_by(Lot.id.desc()).limit(30)):
            step("LOT", item.lot_number, item.created_at, f"Asal {item.source_ref or 'saldo awal'}")
    else:
        fail(f"{code} tidak ditemukan. Coba nomor SO, SPK, PO, invoice, kode barang, atau barcode lot.", 404)
    journals = s.scalars(select(Journal).where(Journal.ref_number.in_(refs)).order_by(Journal.id)).all()
    return {"title": title, "steps": steps, "journals": [
        {"number": j.number, "description": j.description, "amount": float(sum(i.debit for i in j.items))}
        for j in journals]}
