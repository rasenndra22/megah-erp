from fastapi import APIRouter
from sqlalchemy import select

from .. import dataset
from ..deps import Db, allow
from ..models import Customer, Location, Material, MetalPrice, SalesOrder, Supplier
from ..schemas import CsvIn, CustomerIn, MaterialIn, MetalPriceIn, SupplierIn
from ..services import sales
from ..services.core import available, fail, fmt, get, log, now, on_hand

router = APIRouter(prefix="/api/master", tags=["Data Master"])


def plain(row) -> dict:
    result = {}
    for column in row.__table__.columns:
        value = getattr(row, column.name)
        result[column.name] = float(value) if column.type.python_type.__name__ == "Decimal" else value
    return result


def save(s, model, body, module: str, row=None):
    clash = s.scalar(select(model).where(model.code == body.code))
    if clash and clash is not row:
        fail(f"Kode {body.code} sudah dipakai {clash.name}.")
    if row is None:
        row = model()
        s.add(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    log(s, module, f"Data {body.name} disimpan", body.code)
    s.commit()
    return plain(row)


@router.get("/materials")
def materials(s: Db):
    return [{**plain(m), "on_hand": float(on_hand(s, m.id)), "available": float(available(s, m.id))}
            for m in s.scalars(select(Material).order_by(Material.code))]


@router.post("/materials", status_code=201, dependencies=[allow("GUDANG", "PURCHASING", "RND")])
def create_material(body: MaterialIn, s: Db):
    return save(s, Material, body, "Inventory")


@router.post("/materials/import", dependencies=[allow("GUDANG", "PURCHASING", "RND")])
def import_materials(body: CsvIn, s: Db):
    """Upload massal dengan kolom yang sama seperti dataset_erp.csv (baris MATERIAL)."""
    result = dataset.import_materials(s, body.csv)
    log(s, "Inventory", f"Upload massal: {result['created']} material baru, {result['updated']} diperbarui")
    s.commit()
    return result


@router.get("/locations")
def locations(s: Db):
    return [plain(x) for x in s.scalars(select(Location).order_by(Location.id))]


@router.get("/customers")
def customers(s: Db):
    result = []
    for c in s.scalars(select(Customer).order_by(Customer.code)):
        orders = s.scalars(select(SalesOrder).where(
            SalesOrder.customer_id == c.id, SalesOrder.status.not_in(("QUOTATION", "BATAL")))).all()
        result.append({**plain(c), "receivable": float(sales.receivable(s, c.id)),
                       "exposure": float(sales.exposure(s, c.id)), "orders": len(orders),
                       "revenue": float(sum(o.total for o in orders if o.status in ("DITAGIH", "LUNAS")))})
    return result


@router.post("/customers", status_code=201, dependencies=[allow("SALES", "FINANCE")])
def create_customer(body: CustomerIn, s: Db):
    return save(s, Customer, body, "Customers")


@router.put("/customers/{customer_id}", dependencies=[allow("SALES", "FINANCE")])
def update_customer(customer_id: int, body: CustomerIn, s: Db):
    customer = get(s, Customer, customer_id, "Customer")
    changed = (body.credit_limit, body.payment_terms_days) != (customer.credit_limit, customer.payment_terms_days)
    if changed and s.info["role"] == "SALES":
        fail("Termin dan batas kredit hanya dapat diubah Finance.", 403)
    return save(s, Customer, body, "Customers", customer)


@router.get("/suppliers")
def suppliers(s: Db):
    return [plain(x) for x in s.scalars(select(Supplier).order_by(Supplier.code))]


@router.post("/suppliers", status_code=201, dependencies=[allow("PURCHASING")])
def create_supplier(body: SupplierIn, s: Db):
    return save(s, Supplier, body, "Procurement")


@router.get("/metal-prices")
def metal_prices(s: Db):
    rows = s.scalars(select(MetalPrice).order_by(MetalPrice.valid_from.desc(), MetalPrice.id.desc())).all()
    latest: dict[str, dict] = {}
    for row in rows:
        entry = latest.setdefault(row.kadar, {"kadar": row.kadar, "price": float(row.price_per_gram),
                                              "valid_from": row.valid_from, "previous": None})
        if entry["valid_from"] != row.valid_from and entry["previous"] is None:
            entry["previous"] = float(row.price_per_gram)
    return sorted(latest.values(), key=lambda x: -x["price"])


@router.post("/metal-prices", dependencies=[allow("FINANCE")])
def set_metal_price(body: MetalPriceIn, s: Db):
    today = now(s).date()
    row = s.scalar(select(MetalPrice).where(MetalPrice.kadar == body.kadar, MetalPrice.valid_from == today))
    if row is None:
        row = MetalPrice(kadar=body.kadar, valid_from=today)
        s.add(row)
    row.price_per_gram = body.price_per_gram
    log(s, "Finance", f"Harga logam {body.kadar} menjadi Rp {fmt(body.price_per_gram)}/gr")
    s.commit()
    return {"ok": True}


@router.post("/reset", dependencies=[allow()])
def reset(s: Db):
    """Kosongkan database lalu muat ulang dataset_erp.csv."""
    dataset.reset(s)
    return {"ok": True}
