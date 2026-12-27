"""Pemuat dataset tunggal `data/dataset_erp.csv`.

Kolom `jenis` menentukan isi baris: data master, saldo awal, atau transaksi. Baris transaksi diputar ulang
menurut tanggal lewat layanan proses yang sama dengan aplikasi, sehingga stok, jurnal, dan dashboard
berasal dari satu sumber.
"""
import csv
import io
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, delete, insert, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from .database import Base
from .models import (
    ZERO, Account, Activity, Bom, BomLine, Customer, Forecast, Location, Lot, Material, MetalPrice, Routing,
    Stock, Supplier, WorkCenter,
)
from .schemas import MaterialIn
from .services import inventory, production, purchasing, sales
from .services.core import CASH, EQUITY, INVENTORY, auto_allocate, fail, move, post_journal

DATASET = Path(__file__).resolve().parents[1] / "data" / "dataset_erp.csv"
ACCOUNT_TABLES = ("users", "login_sessions", "login_failures")
SALES_STEPS = ("QUOTATION", "PESANAN", "DIKIRIM", "DITAGIH", "LUNAS")
PURCHASE_STEPS = ("DIAJUKAN", "DISETUJUI", "PO", "DIRILIS", "DITERIMA", "DIFAKTURKAN", "LUNAS")
SPK_STEPS = ("DIRENCANAKAN", "DIRILIS", "DIKERJAKAN", "MENUNGGU_TERIMA", "SELESAI")
TRANSFER_STEPS = ("DIMINTA", "DIKIRIM", "DITERIMA")

Row = dict[str, str]
Event = tuple[datetime, int, str, int, Callable[[], None]]


def parse(text: str) -> list[Row]:
    """Baca CSV berpemisah koma atau titik koma (hasil simpan Excel Indonesia)."""
    text = text.lstrip("\ufeff")
    header = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if header.count(";") > header.count(",") else ",")
    rows = []
    for line, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): v.strip() if isinstance(v, str) else "" for k, v in raw.items()}
        if any(row.values()):
            rows.append({**row, "baris": str(line)})
    if not rows or "jenis" not in rows[0]:
        fail("CSV harus berisi kolom 'jenis' dan minimal satu baris data.", 422)
    return rows


def number(row: Row, key: str) -> Decimal:
    text = row.get(key, "").replace(" ", "")
    if not text:
        return ZERO
    if "," in text and "." in text:
        thousands = "." if text.rfind(",") > text.rfind(".") else ","
        text = text.replace(thousands, "")
    try:
        value = Decimal(text.replace(",", "."))
    except InvalidOperation:
        value = Decimal("NaN")
    if not value.is_finite():
        fail(f"Baris {row['baris']}: kolom {key} berisi '{row[key]}', seharusnya angka.", 422)
    return value


def day(row: Row) -> date:
    text = row.get("tanggal", "")
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    fail(f"Baris {row['baris']}: tanggal '{text}' tidak dikenali (pakai 2026-07-31 atau 31/07/2026).", 422)


def step_of(row: Row, steps: tuple[str, ...]) -> int:
    if row["status"] not in steps:
        fail(f"Baris {row['baris']}: status '{row['status']}' tidak dikenal. Pilihan: {', '.join(steps)}.", 422)
    return steps.index(row["status"])


def material_input(row: Row) -> MaterialIn:
    try:
        return MaterialIn(
            code=row.get("kode"), name=row.get("nama"), category=row.get("kategori"), family=row.get("family", ""),
            kadar=row.get("kadar", ""), standard_weight=number(row, "berat_gram"), base_uom=row.get("satuan"),
            alt_uom=row.get("satuan_alt", ""), standard_price=number(row, "harga"),
            lead_time_days=int(number(row, "lead_time_hari")), min_stock=number(row, "stok_minimum"))
    except ValidationError as error:
        first = error.errors()[0]
        fail(f"Baris {row['baris']}: {first['loc'][0]} tidak valid ({first['msg']}).", 422)


def import_materials(s: Session, text: str) -> dict:
    created = updated = 0
    rows = [r for r in parse(text) if r["jenis"].upper() == "MATERIAL"]
    if not rows:
        fail("Tidak ada baris dengan jenis MATERIAL.", 422)
    for row in rows:
        body = material_input(row)
        material = s.scalar(select(Material).where(Material.code == body.code))
        if material is None:
            material = Material()
            s.add(material)
            created += 1
        else:
            if (material.category, material.base_uom) != (body.category, body.base_uom):
                fail(f"Baris {row['baris']}: kategori dan satuan {body.code} tidak boleh berubah.")
            updated += 1
        for key, value in body.model_dump().items():
            setattr(material, key, value)
        s.flush()
    return {"created": created, "updated": updated}


class Loader:
    def __init__(self, s: Session, rows: list[Row]):
        self.s = s
        self.rows: dict[str, list[Row]] = defaultdict(list)
        for row in rows:
            self.rows[row["jenis"].upper()].append(row)
        self.codes: dict[type, dict[str, object]] = {}
        self.events: list[Event] = []

    def find(self, model: type, row: Row, key: str):
        found = self.codes[model].get(row.get(key, ""))
        if found is None:
            fail(f"Baris {row['baris']}: {key} '{row.get(key, '')}' tidak ada di data master.", 422)
        return found

    def add(self, model: type, kind: str, build: Callable[[Row], object], key: str = "kode") -> None:
        self.codes[model] = {}
        for row in self.rows[kind]:
            item = build(row)
            self.s.add(item)
            self.codes[model][row[key]] = item
        self.s.flush()

    def at(self, when: date, hour: int, role: str, row: Row, action: Callable[[], None]) -> None:
        self.events.append((datetime.combine(when, time(hour, int(row["baris"]) % 60)), len(self.events),
                            role, int(row["baris"]), action))

    # ---------- Data master ----------
    def master(self) -> None:
        self.add(Account, "AKUN", lambda r: Account(code=r["kode"], name=r["nama"], account_type=r["kategori"]))
        self.add(Location, "LOKASI", lambda r: Location(
            code=r["kode"], name=r["nama"], location_type=r["kategori"]))
        self.add(Customer, "CUSTOMER", lambda r: Customer(
            code=r["kode"], name=r["nama"], customer_type=r["kategori"],
            payment_terms_days=int(number(r, "termin_hari")), credit_limit=number(r, "nilai")))
        self.add(Supplier, "VENDOR", lambda r: Supplier(
            code=r["kode"], name=r["nama"], category=r["kategori"],
            payment_terms_days=int(number(r, "termin_hari"))))
        self.add(Material, "MATERIAL", lambda r: Material(**material_input(r).model_dump()))
        self.add(WorkCenter, "WORK_CENTER", lambda r: WorkCenter(
            code=r["kode"], name=r["nama"], hours_per_day=number(r, "qty")))
        for r in self.rows["HARGA_LOGAM"]:
            self.s.add(MetalPrice(kadar=r["kadar"], valid_from=day(r), price_per_gram=number(r, "harga")))
        for r in self.rows["ROUTING"]:
            self.s.add(Routing(family=r["family"], seq=int(r["kode"]), name=r["nama"],
                               work_center=self.find(WorkCenter, r, "referensi"), minutes_per_unit=number(r, "qty")))
        boms: dict[str, Bom] = {}
        for r in self.rows["BOM"]:
            bom = boms.get(r["kode"])
            if bom is None:
                bom = boms[r["kode"]] = Bom(material=self.find(Material, r, "kode"), status=r["status"])
                self.s.add(bom)
            bom.lines.append(BomLine(component=self.find(Material, r, "material"), quantity=number(r, "qty")))
        for bom in boms.values():
            if bom.status == "FINAL":
                bom.material.standard_weight = production.bom_weight(bom.lines)
        self.s.flush()

    def opening(self) -> None:
        """Saldo awal: kas dan stok, dengan lawan akun modal."""
        s = self.s
        entries: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for r in self.rows["STOK"]:
            s.info["now"] = datetime.combine(day(r), time(8))
            material = self.find(Material, r, "material")
            lot = Lot(lot_number=r["lot"], material=material, kadar=r["kadar"] or material.kadar,
                      weight_per_unit=number(r, "berat_gram") or material.standard_weight,
                      unit_cost=number(r, "harga"), alt_per_unit=ZERO, source_type="AWAL", source_ref="",
                      created_at=s.info["now"])
            s.add(lot)
            s.flush()
            move(s, "SALDO-AWAL", "SALDO_AWAL", lot, number(r, "qty"), target=self.find(Location, r, "lokasi").id)
            entries[INVENTORY[material.category]] += number(r, "qty") * lot.unit_cost
        for r in self.rows["AKUN"]:
            if r["kode"] == CASH:
                entries[CASH] += number(r, "nilai")
        rows = [(account, value.quantize(Decimal("1")), ZERO) for account, value in entries.items()]
        post_journal(s, "SALDO-AWAL", "Saldo awal", rows + [(EQUITY, ZERO, sum((x[1] for x in rows), ZERO))])

    # ---------- Transaksi ----------
    def sale(self, rows: list[Row]) -> None:
        s, r, when, step, doc = self.s, rows[0], day(rows[0]), step_of(rows[0], SALES_STEPS), {}
        customer, location = self.find(Customer, r, "mitra"), self.find(Location, r, "lokasi")
        lines = [{"material_id": self.find(Material, x, "material").id, "quantity": number(x, "qty")} for x in rows]

        def order():
            doc["order"] = sales.create_order(s, customer.id, location.id, lines,
                                              "quotation" if step == 0 else "order", r["keterangan"])

        def deliver():
            needs = sales.order_needs(doc["order"])
            doc["delivery"] = sales.deliver(s, doc["order"], auto_allocate(s, needs, prefer=location.id))

        def bill():
            doc["billing"] = sales.create_billing(s, doc["delivery"])

        def pay():
            method = "TUNAI" if customer.payment_terms_days == 0 else "TRANSFER"
            sales.receive_payment(s, doc["billing"], doc["billing"].total, method)

        later = when if customer.payment_terms_days == 0 else when + timedelta(days=1)
        paid = when + timedelta(days=customer.payment_terms_days)
        for index, (at, hour, role, action) in enumerate([
                (when, 10, "SALES", order), (later, 14, "GUDANG", deliver),
                (later, 15, "FINANCE", bill), (max(later, paid), 16, "FINANCE", pay)]):
            if index <= max(step - 1, 0):
                self.at(at, hour, role, r, action)

    def purchase(self, r: Row) -> None:
        s, when, step, doc = self.s, day(r), step_of(r, PURCHASE_STEPS), {}
        material, supplier = self.find(Material, r, "material"), self.find(Supplier, r, "mitra")
        location, quantity, price = self.find(Location, r, "lokasi"), number(r, "qty"), number(r, "harga")
        arrival = when + timedelta(days=1 + int(number(r, "lead_time_hari") or material.lead_time_days))

        def request():
            doc["pr"] = purchasing.create_requisition(s, material.id, quantity, r["keterangan"])

        def approve():
            purchasing.decide_requisition(s, doc["pr"], True)

        def order():
            doc["po"] = purchasing.create_po(s, doc["pr"], supplier.id, price, arrival)

        def release():
            if doc["po"].status == "MENUNGGU_RILIS":
                purchasing.release_po(s, doc["po"])

        def receive():
            alt = max(Decimal(1), (quantity / 50).quantize(Decimal(1))) if material.alt_uom else None
            purchasing.receive_goods(s, doc["po"], quantity, location.id, alt)

        def invoice():
            doc["invoice"] = purchasing.create_invoice(
                s, doc["po"], r["referensi"] or r["kode"], quantity, number(r, "nilai") or price)

        def pay():
            purchasing.pay_invoice(s, doc["invoice"], doc["invoice"].amount)

        next_day = when + timedelta(days=1)
        for index, (at, hour, role, action) in enumerate([
                (when, 9, "PPIC", request), (when, 13, "MANAGER", approve), (next_day, 9, "PURCHASING", order),
                (next_day, 11, "MANAGER", release), (arrival, 8, "GUDANG", receive),
                (arrival, 15, "FINANCE", invoice),
                (arrival + timedelta(days=supplier.payment_terms_days), 11, "FINANCE", pay)]):
            if index <= step:
                self.at(at, hour, role, r, action)

    def production(self, r: Row) -> None:
        s, when, step, doc = self.s, day(r), step_of(r, SPK_STEPS), {}
        material, location = self.find(Material, r, "material"), self.find(Location, r, "lokasi")
        quantity = number(r, "qty")
        finish = when + timedelta(days=production.production_days(s, material, quantity))
        operations = len(production.routing_of(s, material))

        def plan():
            doc["spk"] = production.create_spk(s, material, quantity, when, r["keterangan"])

        def release():
            production.release_spk(s, doc["spk"])

        def issue():
            production.issue_material(s, doc["spk"], auto_allocate(s, production.requirements(s, doc["spk"])))
            if operations > 1:
                production.confirm_operation(s, doc["spk"])

        def finish_operations():
            for _ in range(operations - 2):
                production.confirm_operation(s, doc["spk"])
            production.confirm_operation(s, doc["spk"], number(r, "nilai") or quantity, number(r, "berat_gram"))

        def receive():
            production.receive_output(s, doc["spk"], location.id)

        for index, (at, hour, role, action) in enumerate([
                (when, 8, "PPIC", plan), (when, 9, "PPIC", release), (when, 11, "GUDANG", issue),
                (finish, 13, "PRODUKSI", finish_operations), (finish, 15, "GUDANG", receive)]):
            if index <= step:
                self.at(at, hour, role, r, action)

    def transfer(self, r: Row) -> None:
        s, when, step, doc = self.s, day(r), step_of(r, TRANSFER_STEPS), {}
        material, target = self.find(Material, r, "material"), self.find(Location, r, "lokasi")
        source = self.find(Location, r, "referensi")

        def request():
            doc["transfer"] = inventory.request_transfer(s, material.id, number(r, "qty"), target.id)

        def send():
            lot = s.scalar(select(Lot).join(Stock).where(
                Lot.material_id == material.id, Stock.location_id == source.id,
                Stock.quantity >= number(r, "qty")).order_by(Lot.id).limit(1))
            if lot is None:
                fail(f"Tidak ada satu lot {material.name} yang cukup di {source.name}.")
            inventory.send_transfer(s, doc["transfer"], lot.lot_number, source.id)

        def receive():
            inventory.receive_transfer(s, doc["transfer"], doc["transfer"].lot.lot_number)

        for index, (at, hour, role, action) in enumerate([
                (when, 9, "SALES", request), (when, 12, "GUDANG", send),
                (when + timedelta(days=1), 10, "SALES", receive)]):
            if index <= step:
                self.at(at, hour, role, r, action)

    def run(self) -> None:
        s = self.s
        self.master()
        self.opening()
        orders: dict[str, list[Row]] = defaultdict(list)
        for r in self.rows["PENJUALAN"]:
            orders[r["kode"]].append(r)
        for rows in orders.values():
            self.sale(rows)
        for kind, build in (("PEMBELIAN", self.purchase), ("PRODUKSI", self.production), ("TRANSFER", self.transfer)):
            for r in self.rows[kind]:
                build(r)
        for r in self.rows["FORECAST"]:
            s.add(Forecast(material=self.find(Material, r, "material"), quantity=number(r, "qty"), status="AKTIF",
                           created_at=datetime.combine(day(r), time(9))))
        s.execute(delete(Activity))
        for when, _, role, line, action in sorted(self.events, key=lambda e: e[:2]):
            s.info.update(now=when, role=role)
            try:
                action()
                s.flush()
            except HTTPException as error:
                fail(f"Dataset baris {line} ({when:%d/%m/%Y}): {error.detail}", 422)


def load(s: Session, path: Path = DATASET) -> None:
    try:
        Loader(s, parse(path.read_text(encoding="utf-8-sig"))).run()
        s.commit()
    except HTTPException as error:
        s.rollback()
        raise HTTPException(error.status_code, f"{path.name}: {error.detail}") from error
    except Exception:
        s.rollback()
        raise
    finally:
        s.info.pop("now", None)


def reset(s: Session) -> None:
    """Ganti semua isi tabel, kecuali akun login, dengan dataset. Jika dataset salah, data lama tetap utuh.

    Dataset diputar di database sementara di memori lalu disalin sekaligus. Memutarnya langsung di database
    online berarti belasan ribu permintaan jaringan.
    """
    memory = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    tables = [t for t in Base.metadata.sorted_tables if t.name not in ACCOUNT_TABLES]
    try:
        Base.metadata.create_all(memory)
        with Session(memory, autoflush=False, expire_on_commit=False) as draft:
            load(draft)
            rows = {t.name: [dict(r) for r in draft.execute(select(t)).mappings()] for t in tables}
    finally:
        memory.dispose()
    for table in reversed(tables):
        s.execute(delete(table))
    s.expunge_all()
    for table in tables:
        if rows[table.name]:
            s.execute(insert(table), rows[table.name])
        if s.get_bind().dialect.name == "postgresql" and "id" in table.c:  # lanjutkan nomor id setelah salinan
            s.execute(text(f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                           f"(SELECT COALESCE(MAX(id), 0) + 1 FROM {table.name}), false)"))
    s.commit()
