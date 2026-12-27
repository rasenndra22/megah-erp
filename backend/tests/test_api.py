"""Tes alur bisnis lewat API, memakai dataset yang sama dengan aplikasi."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import dataset
from app.database import Base
from app.deps import COOKIE, get_db
from app.main import app
from app.models import Journal, JournalItem, Stock, User
from app.services import auth


class Api:
    """Pembungkus klien: setiap panggilan menyebut peran yang bertindak."""

    def __init__(self, client: TestClient, sessions):
        self.client, self.sessions = client, sessions

    def get(self, path: str):
        response = self.client.get(f"/api/{path}")
        assert response.status_code == 200, response.text
        return response.json()

    def post(self, role: str, path: str, body: dict | None = None, code: int | None = None):
        response = self.client.post(f"/api/{path}", json=body or {}, headers={"X-Role": role})
        if code is None:
            assert response.status_code < 300, response.text
        else:
            assert response.status_code == code, response.text
        return response.json()

    def material(self, code: str) -> dict:
        return next(m for m in self.get("master/materials") if m["code"] == code)

    def location(self, code: str) -> int:
        return next(x["id"] for x in self.get("master/locations") if x["code"] == code)

    def customer(self, code: str) -> int:
        return next(x["id"] for x in self.get("master/customers") if x["code"] == code)

    def supplier(self, code: str) -> int:
        return next(x["id"] for x in self.get("master/suppliers") if x["code"] == code)

    def one(self, path: str, number: str) -> dict:
        return next(x for x in self.get(path) if x["number"] == number)

    def pick(self, needs: dict[int, float]) -> list[dict]:
        rows = []
        for material_id, need in needs.items():
            for x in self.get("inventory/stock"):
                if x["material_id"] == material_id and need > 1e-9:
                    take = round(min(need, x["quantity"]), 3)
                    rows.append({"lot_id": x["lot_id"], "location_id": x["location_id"], "quantity": take})
                    need = round(need - take, 3)
            assert need <= 1e-9
        return rows

    def balanced(self) -> None:
        with self.sessions() as s:
            unbalanced = s.execute(select(JournalItem.journal_id).group_by(JournalItem.journal_id).having(
                func.sum(JournalItem.debit) != func.sum(JournalItem.credit))).all()
            assert not unbalanced
            assert s.scalar(select(func.count()).select_from(Stock).where(Stock.quantity < 0)) == 0
        report = self.get("finance/statements")
        assert report["total_assets"] == pytest.approx(report["total_liabilities_equity"])


@pytest.fixture(scope="session")
def seeded():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(engine, autoflush=False, expire_on_commit=False)() as s:
        dataset.load(s)
    return engine.raw_connection().driver_connection.serialize()


@pytest.fixture
def api(seeded):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    engine.raw_connection().driver_connection.deserialize(seeded)
    sessions = sessionmaker(engine, autoflush=False, expire_on_commit=False)

    def override():
        with sessions() as s:
            yield s

    app.dependency_overrides[get_db] = override
    with sessions() as s:  # Head Office boleh bertindak sebagai peran lain lewat X-Role
        s.add(User(username="headoffice", role="ADMIN", password_hash=auth.hash_password("sandi-uji")))
        s.commit()
        _, token = auth.login(s, "headoffice", "sandi-uji")
    yield Api(TestClient(app, cookies={COOKIE: token}), sessions)  # tanpa lifespan: database asli tidak tersentuh
    app.dependency_overrides.clear()
    engine.dispose()


def store_lot(api: Api, location: str = "STORE-CENTER") -> dict:
    location_id = api.location(location)
    return next(x for x in api.get("inventory/stock")
                if x["location_id"] == location_id and x["category"] == "FG" and x["quantity"] >= 2)


# ---------- Dataset ----------
def test_dataset_is_consistent(api):
    api.balanced()
    assert len(api.get("sales/orders")) > 100
    with api.sessions() as s:  # setiap jurnal otomatis punya dokumen asal
        assert s.scalar(select(func.count()).select_from(Journal).where(Journal.ref_number == "")) == 0
    roles = {t["role"] for t in api.get("tasks")}
    assert roles == {"SALES", "RND", "PPIC", "MANAGER", "PURCHASING", "GUDANG", "PRODUKSI", "FINANCE"}


def test_stock_value_equals_ledger(api):
    stock = api.get("inventory/stock")
    assets = {x["code"]: x["amount"] for x in api.get("finance/statements")["assets"]}
    in_transit = [t for t in api.get("inventory/transfers") if t["status"] == "DALAM_PERJALANAN"]
    cost = {x["lot"]: x["value"] / x["quantity"] for x in stock}
    finished = sum(x["value"] for x in stock if x["category"] == "FG")
    finished += sum(t["quantity"] * cost[t["lot"]] for t in in_transit)
    assert finished == pytest.approx(assets["1330"], abs=200)  # pembulatan rupiah per jurnal
    assert sum(x["value"] for x in stock if x["category"] != "FG") == pytest.approx(assets["1310"], abs=200)


def test_dataset_accepts_excel_format_and_reports_line():
    rows = dataset.parse("jenis;kode;tanggal;harga\nMATERIAL;X;31/07/2026;1.250,5\n")
    assert str(dataset.number(rows[0], "harga")) == "1250.5"
    assert dataset.day(rows[0]).isoformat() == "2026-07-31"
    with pytest.raises(Exception, match="Baris 2"):
        dataset.number({"baris": "2", "harga": "abc"}, "harga")


# ---------- Order to Cash ----------
def test_cashier_sale(api):
    lot = store_lot(api)
    body = {"mode": "pos", "customer_id": api.customer("CUS-001"), "location_id": lot["location_id"],
            "payment_method": "TUNAI", "lines": [{"lot_number": lot["lot"], "quantity": 1}]}
    result = api.post("SALES", "sales/orders", body)
    assert result["status"] == "LUNAS"
    line = result["lines"][0]
    assert line["unit_price"] == round(line["weight_gram"] * line["price_per_gram"] + line["making_charge"])
    after = next(x for x in api.get("inventory/stock")
                 if x["lot_id"] == lot["lot_id"] and x["location_id"] == lot["location_id"])
    assert after["quantity"] == lot["quantity"] - 1
    trace = api.get(f"trace/{result['number']}")
    assert [x["kind"] for x in trace["steps"]] == ["PESANAN", "PENGIRIMAN", "INVOICE", "PEMBAYARAN"]
    assert len(trace["journals"]) == 3
    api.balanced()


def test_failed_cashier_sale_leaves_nothing_behind(api):
    lot = store_lot(api)
    before = len(api.get("sales/orders"))
    body = {"mode": "pos", "customer_id": api.customer("CUS-001"), "location_id": api.location("EVENT-01"),
            "lines": [{"lot_number": lot["lot"], "quantity": 1}]}
    api.post("SALES", "sales/orders", body, 409)
    assert len(api.get("sales/orders")) == before


def test_quotation_to_cash(api):
    product = api.material("FG-112")
    body = {"mode": "quotation", "customer_id": api.customer("CUS-002"),
            "location_id": api.location("STORE-CENTER"), "lines": [{"material_id": product["id"], "quantity": 2}]}
    quote = api.post("SALES", "sales/orders", body)
    order = api.post("SALES", f"sales/orders/{quote['id']}/confirm")
    assert order["status"] == "SIAP_KIRIM"
    assert api.material("FG-112")["available"] == product["available"] - 2
    picks = api.pick({product["id"]: 2})
    api.post("GUDANG", f"sales/orders/{order['id']}/deliver",
             {"allocations": [{**picks[0], "quantity": 1}]}, 409)
    delivery = api.post("GUDANG", f"sales/orders/{order['id']}/deliver", {"allocations": picks})
    delivery_id = api.one("sales/deliveries", delivery["number"])["id"]
    bill = api.post("FINANCE", f"sales/deliveries/{delivery_id}/bill", {"tax_percent": 1.1})
    api.post("FINANCE", f"sales/deliveries/{delivery_id}/bill", {"tax_percent": 1.1}, 409)
    billing = api.one("sales/billings", bill["number"])
    pay = f"sales/billings/{billing['id']}/pay"
    api.post("FINANCE", pay, {"amount": billing["total"] + 1}, 409)
    api.post("FINANCE", pay, {"amount": 1000})
    assert api.one("sales/billings", bill["number"])["status"] == "TERBUKA"
    api.post("FINANCE", pay, {"amount": billing["total"] - 1000})
    assert api.one("sales/orders", order["number"])["status"] == "LUNAS"
    api.balanced()


def test_credit_limit_blocks_order(api):
    product = api.material("FG-301")
    body = {"mode": "order", "customer_id": api.customer("CUS-007"),
            "location_id": api.location("STORE-CENTER"), "lines": [{"material_id": product["id"], "quantity": 12}]}
    assert "Batas kredit" in api.post("SALES", "sales/orders", body, 409)["detail"]


# ---------- Peran ----------
def test_role_is_enforced(api):  # akses tanpa login diuji di test_auth.py
    api.post("SALES", "production/mrp", code=403)


def test_sales_cannot_change_credit_terms(api):
    row = next(x for x in api.get("master/customers") if x["code"] == "CUS-002")
    body = {k: row[k] for k in ("code", "name", "customer_type", "payment_terms_days", "credit_limit")}
    url = f"/api/master/customers/{row['id']}"
    raised = {**body, "credit_limit": 9e9}
    assert api.client.put(url, json=raised, headers={"X-Role": "SALES"}).status_code == 403
    assert api.client.put(url, json={**body, "name": "Baru"}, headers={"X-Role": "SALES"}).status_code == 200
    assert api.client.put(url, json=raised, headers={"X-Role": "FINANCE"}).status_code == 200


# ---------- Pesanan tanpa stok -> MRP -> beli -> produksi -> kirim ----------
def test_empty_stock_order_runs_through_both_groups(api):
    waiting = next(x for x in api.get("sales/orders") if x["status"] == "MENUNGGU_STOK")
    chain = next(m for m in api.get("master/materials") if m["code"] == "SC-035")
    for stock in [x for x in api.get("inventory/stock") if x["material_id"] == chain["id"]]:
        api.post("GUDANG", "inventory/issues", {
            "lot_number": stock["lot"], "location_id": stock["location_id"],
            "quantity": stock["quantity"], "reason": "Uji kekurangan komponen"})
    result = api.post("PPIC", "production/mrp")
    spk_number = next(r["document"] for r in result["rows"] if r["code"] == "FG-210")
    pr_number = next(r["document"] for r in result["rows"] if r["code"] == "SC-035")
    again = api.post("PPIC", "production/mrp")
    assert again["created"] == []  # MRP kedua tidak menggandakan dokumen
    spk = api.one("production/spk", spk_number)
    api.post("PPIC", f"production/spk/{spk['id']}/release", code=409)

    pr = api.one("purchasing/requisitions", pr_number)
    order = {"requisition_id": pr["id"], "supplier_id": api.supplier("SUP-004"), "unit_price": 310000,
             "due_date": "2099-01-01"}
    api.post("PURCHASING", "purchasing/orders", order, 409)
    api.post("MANAGER", f"purchasing/requisitions/{pr['id']}/decide", {"approve": True})
    po = api.one("purchasing/orders", api.post("PURCHASING", "purchasing/orders", order)["number"])
    warehouse = api.location("WH-MAIN")
    api.post("GUDANG", f"purchasing/orders/{po['id']}/receive",
             {"quantity": po["quantity"] + 1, "location_id": warehouse}, 409)
    api.post("GUDANG", f"purchasing/orders/{po['id']}/receive",
             {"quantity": po["quantity"], "location_id": warehouse})
    # PO vendor yang terlambat ikut menutup kebutuhan
    late = next(x for x in api.get("purchasing/orders") if x["days_late"] and x["material"] == chain["name"])
    api.post("GUDANG", f"purchasing/orders/{late['id']}/receive",
             {"quantity": late["quantity"], "location_id": warehouse})

    api.post("PPIC", f"production/spk/{spk['id']}/release")
    needs = {x["material_id"]: x["quantity"] for x in spk["needs"]}
    api.post("GUDANG", f"production/spk/{spk['id']}/issue", {"allocations": api.pick(needs)})
    operation = f"production/spk/{spk['id']}/operation"
    api.post("PRODUKSI", operation)
    api.post("PRODUKSI", operation)
    api.post("PRODUKSI", operation, code=422)
    api.post("PRODUKSI", operation, {"good_qty": spk["quantity"], "actual_weight": 999}, 409)
    api.post("PRODUKSI", operation, {"good_qty": spk["quantity"], "actual_weight": 12.8})
    lot = api.post("GUDANG", f"production/spk/{spk['id']}/receive", {"location_id": warehouse})
    assert lot["lot_number"] == spk_number
    assert api.one("sales/orders", waiting["number"])["status"] == "SIAP_KIRIM"
    assert "MATERIAL" in {x["kind"] for x in api.get(f"trace/{spk_number}")["steps"]}
    api.balanced()


def test_bom_must_be_final(api):
    product = api.material("FG-120")
    gold, alloy = api.material("RM-001")["id"], api.material("RM-002")["id"]
    order = {"material_id": product["id"], "quantity": 2, "start_date": "2026-12-28"}
    api.post("PPIC", "production/spk", order, 409)
    api.post("RND", "production/boms", {"material_id": product["id"], "lines": [
        {"component_id": gold, "quantity": 3}, {"component_id": alloy, "quantity": 1}]})
    bom = next(x for x in api.get("production/boms") if x["material_id"] == product["id"])
    assert (bom["status"], bom["weight"]) == ("SEMENTARA", 4)
    api.post("RND", f"production/boms/{bom['id']}/finalize", {"sample_weight": 3.95})
    assert api.material("FG-120")["standard_weight"] == 3.95
    api.post("PPIC", "production/spk", order)


# ---------- Procure to Pay ----------
def test_three_way_match_and_payment(api):
    blocked = next(x for x in api.get("purchasing/invoices") if x["status"] == "DIBLOKIR")
    po_id = api.one("purchasing/orders", blocked["po"])["id"]
    api.post("FINANCE", f"purchasing/orders/{po_id}/invoice",
             {"vendor_ref": "LAIN", "quantity": 1, "unit_price": 12000}, 409)
    api.post("FINANCE", f"purchasing/invoices/{blocked['id']}/pay", {"amount": 1}, 409)
    api.post("FINANCE", f"purchasing/invoices/{blocked['id']}/decide", {"approve": True}, 403)
    api.post("MANAGER", f"purchasing/invoices/{blocked['id']}/decide", {"approve": True})
    api.post("FINANCE", f"purchasing/invoices/{blocked['id']}/pay", {"amount": blocked["amount"]})
    assert api.one("purchasing/invoices", blocked["number"])["status"] == "LUNAS"
    api.balanced()


def test_large_po_needs_manager_then_return(api):
    po = next(x for x in api.get("purchasing/orders") if x["status"] == "MENUNGGU_RILIS")
    receive = f"purchasing/orders/{po['id']}/receive"
    body = {"quantity": po["quantity"], "alt_quantity": 2, "location_id": api.location("WH-MAIN")}
    api.post("GUDANG", receive, body, 409)
    api.post("PURCHASING", f"purchasing/orders/{po['id']}/release", code=403)
    api.post("MANAGER", f"purchasing/orders/{po['id']}/release")
    lot = api.post("GUDANG", receive, body)["lot_number"]
    api.post("GUDANG", f"purchasing/orders/{po['id']}/return",
             {"lot_number": lot, "location_id": body["location_id"], "quantity": 10, "reason": "Kadar tidak sesuai"})
    after = api.one("purchasing/orders", po["number"])
    assert (after["status"], after["received"]) == ("DIRILIS", po["quantity"] - 10)
    api.balanced()


# ---------- Inventory ----------
def test_transfer_requires_matching_scan(api):
    lot = store_lot(api)
    other = next(x for x in api.get("inventory/stock") if x["material_id"] != lot["material_id"])
    number = api.post("SALES", "inventory/transfers", {
        "material_id": lot["material_id"], "quantity": 1, "to_location_id": api.location("STORE-SBY")})["number"]
    path = f"inventory/transfers/{api.one('inventory/transfers', number)['id']}"
    api.post("GUDANG", f"{path}/send", {"lot_number": other["lot"], "from_location_id": other["location_id"]}, 409)
    api.post("GUDANG", f"{path}/send", {"lot_number": lot["lot"], "from_location_id": lot["location_id"]})
    api.post("SALES", f"{path}/receive", {"lot_number": other["lot"]}, 409)
    api.post("SALES", f"{path}/receive", {"lot_number": lot["lot"]})
    assert api.one("inventory/transfers", number)["status"] == "DITERIMA"


def test_stock_count_posts_difference_after_approval(api):
    number = api.post("GUDANG", "inventory/counts", {"location_id": api.location("EVENT-01")})["number"]
    count = api.one("inventory/counts", number)
    assert all(x["system"] is None for x in count["lines"])
    stock = {x["lot"]: x["quantity"] for x in api.get("inventory/stock") if x["location"] == "Stok Event"}
    results = {x["id"]: stock[x["lot"]] for x in count["lines"]}
    missing = count["lines"][0]
    results[missing["id"]] -= 1
    api.post("GUDANG", f"inventory/counts/{count['id']}/submit", {"results": results})
    api.post("GUDANG", f"inventory/counts/{count['id']}/decide", {"approve": True}, 403)
    api.post("MANAGER", f"inventory/counts/{count['id']}/decide", {"approve": True})
    after = {x["lot"]: x["quantity"] for x in api.get("inventory/stock") if x["location"] == "Stok Event"}
    assert after.get(missing["lot"], 0) == stock[missing["lot"]] - 1
    expense = {x["code"]: x["amount"] for x in api.get("finance/statements")["expense"]}
    assert expense["5300"] > 0
    api.balanced()


def test_material_upload(api):
    text = "jenis,kode,nama,kategori,satuan,harga\nMATERIAL,SC-900,Batu Safir,SC,pcs,50000\n"
    assert api.post("GUDANG", "master/materials/import", {"csv": text}) == {"created": 1, "updated": 0}
    assert api.post("GUDANG", "master/materials/import", {"csv": text}) == {"created": 0, "updated": 1}
    api.post("GUDANG", "master/materials/import", {"csv": text.replace("SC,pcs", "XX,pcs")}, 422)


def test_reset_restores_dataset(api):
    before = len(api.get("sales/orders"))
    order = next(x for x in api.get("sales/orders") if x["status"] == "QUOTATION")
    api.post("SALES", f"sales/orders/{order['id']}/cancel")
    api.post("SALES", "master/reset", code=403)
    api.post("ADMIN", "master/reset")
    assert len(api.get("sales/orders")) == before
    assert sum(x["status"] == "QUOTATION" for x in api.get("sales/orders")) == 2
    api.balanced()
