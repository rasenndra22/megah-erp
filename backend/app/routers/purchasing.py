from fastapi import APIRouter
from sqlalchemy import select

from ..deps import Db, allow
from ..models import PurchaseOrder, PurchaseRequisition, VendorInvoice
from ..schemas import Decision, InvoiceIn, PaymentIn, PoIn, ReceiptIn, RequisitionIn, ReturnIn
from ..services import purchasing
from ..services.core import find_lot, get, now

router = APIRouter(prefix="/api/purchasing", tags=["Procure to Pay"])


@router.get("/requisitions")
def list_requisitions(s: Db):
    return [{"id": x.id, "number": x.number, "material": x.material.name, "uom": x.material.base_uom,
             "quantity": float(x.quantity), "source": x.source, "status": x.status, "note": x.note,
             "standard_price": float(x.material.standard_price), "lead_time_days": x.material.lead_time_days,
             "created_at": x.created_at}
            for x in s.scalars(select(PurchaseRequisition).order_by(PurchaseRequisition.id.desc()))]


@router.post("/requisitions", status_code=201, dependencies=[allow("PPIC", "GUDANG")])
def create_requisition(body: RequisitionIn, s: Db):
    pr = purchasing.create_requisition(s, body.material_id, body.quantity, body.note)
    s.commit()
    return {"number": pr.number}


@router.post("/requisitions/{pr_id}/decide", dependencies=[allow("MANAGER")])
def decide_requisition(pr_id: int, body: Decision, s: Db):
    purchasing.decide_requisition(s, get(s, PurchaseRequisition, pr_id, "PR"), body.approve, body.reason)
    s.commit()
    return {"ok": True}


@router.get("/orders")
def list_orders(s: Db):
    today = now(s).date()
    return [{"id": x.id, "number": x.number, "requisition": x.requisition.number, "supplier": x.supplier.name,
             "material": x.material.name, "uom": x.material.base_uom, "alt_uom": x.material.alt_uom,
             "quantity": float(x.quantity), "received": float(x.received_qty), "invoiced": float(x.invoiced_qty),
             "unit_price": float(x.unit_price), "total": float(x.quantity * x.unit_price),
             "due_date": x.due_date, "status": x.status, "created_at": x.created_at,
             "days_late": max(0, (today - x.due_date).days) if x.status == "DIRILIS" else 0}
            for x in s.scalars(select(PurchaseOrder).order_by(PurchaseOrder.id.desc()))]


@router.post("/orders", status_code=201, dependencies=[allow("PURCHASING")])
def create_po(body: PoIn, s: Db):
    pr = get(s, PurchaseRequisition, body.requisition_id, "PR")
    po = purchasing.create_po(s, pr, body.supplier_id, body.unit_price, body.due_date)
    s.commit()
    return {"number": po.number, "status": po.status}


@router.post("/orders/{po_id}/release", dependencies=[allow("MANAGER")])
def release(po_id: int, s: Db):
    purchasing.release_po(s, get(s, PurchaseOrder, po_id, "PO"))
    s.commit()
    return {"ok": True}


@router.post("/orders/{po_id}/receive", status_code=201, dependencies=[allow("GUDANG")])
def receive(po_id: int, body: ReceiptIn, s: Db):
    lot = purchasing.receive_goods(s, get(s, PurchaseOrder, po_id, "PO"), body.quantity, body.location_id,
                                   body.alt_quantity)
    s.commit()
    return {"number": lot.lot_number, "lot_number": lot.lot_number}


@router.post("/orders/{po_id}/return", dependencies=[allow("GUDANG")])
def return_goods(po_id: int, body: ReturnIn, s: Db):
    purchasing.return_goods(s, get(s, PurchaseOrder, po_id, "PO"), find_lot(s, body.lot_number),
                            body.location_id, body.quantity, body.reason)
    s.commit()
    return {"ok": True}


@router.get("/invoices")
def list_invoices(s: Db):
    today = now(s).date()
    return [{"id": x.id, "number": x.number, "vendor_ref": x.vendor_ref, "po": x.po.number,
             "supplier": x.po.supplier.name, "quantity": float(x.quantity), "uom": x.po.material.base_uom,
             "unit_price": float(x.unit_price), "amount": float(x.amount), "open": float(x.amount - x.paid),
             "due_date": x.due_date, "status": x.status, "block_reason": x.block_reason,
             "days_overdue": max(0, (today - x.due_date).days) if x.status == "TERBUKA" else 0}
            for x in s.scalars(select(VendorInvoice).order_by(VendorInvoice.id.desc()))]


@router.post("/orders/{po_id}/invoice", status_code=201, dependencies=[allow("FINANCE")])
def create_invoice(po_id: int, body: InvoiceIn, s: Db):
    invoice = purchasing.create_invoice(s, get(s, PurchaseOrder, po_id, "PO"), body.vendor_ref, body.quantity,
                                        body.unit_price)
    s.commit()
    return {"number": invoice.number, "status": invoice.status, "block_reason": invoice.block_reason}


@router.post("/invoices/{invoice_id}/decide", dependencies=[allow("MANAGER")])
def decide_invoice(invoice_id: int, body: Decision, s: Db):
    purchasing.decide_invoice(s, get(s, VendorInvoice, invoice_id, "Faktur"), body.approve)
    s.commit()
    return {"ok": True}


@router.post("/invoices/{invoice_id}/pay", status_code=201, dependencies=[allow("FINANCE")])
def pay(invoice_id: int, body: PaymentIn, s: Db):
    payment = purchasing.pay_invoice(s, get(s, VendorInvoice, invoice_id, "Faktur"), body.amount)
    s.commit()
    return {"number": payment.number}
