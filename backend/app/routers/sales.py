from fastapi import APIRouter
from sqlalchemy import select

from ..deps import Db, allow
from ..models import Billing, Delivery, Material, SalesOrder, Stock
from ..schemas import Allocations, BillingIn, OrderIn, PaymentIn
from ..services import sales
from ..services.core import find_lot, get

router = APIRouter(prefix="/api/sales", tags=["Order to Cash"])


def order_view(order: SalesOrder) -> dict:
    return {
        "id": order.id, "number": order.number, "quotation": order.quotation_number, "status": order.status,
        "customer": order.customer.name, "location": order.location.name, "note": order.note,
        "created_at": order.created_at, "total": float(order.total),
        "lines": [{
            "material_id": x.material_id, "material": x.material.name, "uom": x.material.base_uom,
            "lot_id": x.lot_id, "lot": x.lot.lot_number if x.lot else None, "quantity": float(x.quantity),
            "weight_gram": float(x.weight_gram), "price_per_gram": float(x.price_per_gram),
            "making_charge": float(x.making_charge), "unit_price": float(x.unit_price)} for x in order.lines],
    }


@router.get("/orders")
def list_orders(s: Db):
    return [order_view(o) for o in s.scalars(select(SalesOrder).order_by(SalesOrder.id.desc()))]


@router.get("/scan/{code}")
def scan(code: str, s: Db):
    """Identifikasi barang dan harga jual hari ini dari barcode."""
    lot = find_lot(s, code)
    stocks = s.scalars(select(Stock).where(Stock.lot_id == lot.id, Stock.quantity > 0)).all()
    price = sales.price_of(s, lot.material, lot)
    return {"lot_number": lot.lot_number, "material_id": lot.material_id, "material": lot.material.name,
            "kadar": lot.kadar, **{k: float(v) for k, v in price.items()},
            "stocks": [{"location_id": x.location_id, "location": x.location.name, "quantity": float(x.quantity)}
                       for x in stocks]}


@router.get("/price/{material_id}")
def price(material_id: int, s: Db):
    """Harga estimasi pesanan tanpa stok: memakai berat standar."""
    material = get(s, Material, material_id, "Produk")
    return {"material_id": material.id, "material": material.name, "kadar": material.kadar,
            **{k: float(v) for k, v in sales.price_of(s, material).items()}}


@router.post("/orders", status_code=201, dependencies=[allow("SALES")])
def create(body: OrderIn, s: Db):
    lines = [x.model_dump() for x in body.lines]
    if body.mode == "pos":
        billing = sales.direct_sale(s, body.customer_id, body.location_id, lines, body.payment_method)
        order = billing.delivery.order
        result = {**order_view(order), "billing": billing.number, "tax": float(billing.tax),
                  "grand_total": float(billing.total)}
    else:
        order = sales.create_order(s, body.customer_id, body.location_id, lines, body.mode, body.note)
        result = order_view(order)
    s.commit()
    return result


@router.post("/orders/{order_id}/confirm", dependencies=[allow("SALES")])
def confirm(order_id: int, s: Db):
    order = get(s, SalesOrder, order_id, "Pesanan")
    sales.confirm_order(s, order)
    s.commit()
    return order_view(order)


@router.post("/orders/{order_id}/cancel", dependencies=[allow("SALES")])
def cancel(order_id: int, s: Db):
    order = get(s, SalesOrder, order_id, "Pesanan")
    sales.cancel_order(s, order)
    s.commit()
    return order_view(order)


@router.post("/orders/{order_id}/deliver", status_code=201, dependencies=[allow("GUDANG")])
def deliver(order_id: int, body: Allocations, s: Db):
    delivery = sales.deliver(s, get(s, SalesOrder, order_id, "Pesanan"), body.rows())
    s.commit()
    return {"number": delivery.number}


@router.get("/deliveries")
def list_deliveries(s: Db):
    return [{"id": d.id, "number": d.number, "order": d.order.number, "customer": d.order.customer.name,
             "location": d.order.location.name, "created_at": d.created_at, "status": d.order.status,
             "total": float(d.order.total)} for d in s.scalars(select(Delivery).order_by(Delivery.id.desc()))]


@router.post("/deliveries/{delivery_id}/bill", status_code=201, dependencies=[allow("FINANCE")])
def bill(delivery_id: int, body: BillingIn, s: Db):
    billing = sales.create_billing(s, get(s, Delivery, delivery_id, "Pengiriman"), body.tax_percent)
    s.commit()
    return {"number": billing.number}


@router.get("/billings")
def list_billings(s: Db):
    today = sales.now(s).date()
    return [{"id": b.id, "number": b.number, "order": b.delivery.order.number, "customer": b.customer.name,
             "created_at": b.created_at, "due_date": b.due_date, "subtotal": float(b.subtotal),
             "tax": float(b.tax), "total": float(b.total), "open": float(b.total - b.paid), "status": b.status,
             "days_overdue": max(0, (today - b.due_date).days) if b.status == "TERBUKA" else 0}
            for b in s.scalars(select(Billing).order_by(Billing.id.desc()))]


@router.post("/billings/{billing_id}/pay", status_code=201, dependencies=[allow("FINANCE")])
def pay(billing_id: int, body: PaymentIn, s: Db):
    payment = sales.receive_payment(s, get(s, Billing, billing_id, "Invoice"), body.amount, body.method)
    s.commit()
    return {"number": payment.number}
