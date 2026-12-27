"""Plan to Produce: BOM, MRP, kapasitas, SPK, konfirmasi, dan penerimaan barang jadi."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    ZERO, Bom, BomLine, Forecast, Location, Lot, Material, PurchaseOrder, PurchaseRequisition, Routing,
    SalesLine, SalesOrder, Spk, WorkCenter,
)
from .core import (
    INVENTORY, WIP, available, check_allocations, fail, fmt, get, log, move, next_number, now,
    on_hand, post_journal,
)
from .purchasing import create_requisition
from .sales import recheck_orders

OPEN_SPK = ("DIRENCANAKAN", "DIRILIS", "DIKERJAKAN", "MENUNGGU_TERIMA")
WORK_DAYS = 6


# ---------- BOM ----------
def bom_weight(lines: list[BomLine]) -> Decimal:
    """Berat teoritis barang jadi = jumlah komponen x berat per satuan komponen."""
    return sum((line.quantity * line.component.standard_weight for line in lines), ZERO)


def save_bom(s: Session, material_id: int, lines: list[dict]) -> Bom:
    material = get(s, Material, material_id, "Produk")
    if material.category == "RM":
        fail("BOM hanya untuk barang jadi atau komponen.", 422)
    ids = [line["component_id"] for line in lines]
    if len(set(ids)) != len(ids):
        fail("Komponen yang sama muncul lebih dari sekali.", 422)
    if material_id in ids:
        fail("Produk tidak boleh menjadi komponennya sendiri.", 422)
    for component_id in ids:
        component = get(s, Material, component_id, "Komponen")
        if component.category == "FG" or (material.category == "SC" and component.category != "RM"):
            fail(f"{component.name} tidak dapat menjadi komponen {material.name}.", 422)
    bom = s.scalar(select(Bom).where(Bom.material_id == material_id))
    if bom is None:
        bom = Bom(material=material)
        s.add(bom)
    bom.lines = [BomLine(component=get(s, Material, line["component_id"], "Komponen"),
                         quantity=Decimal(str(line["quantity"]))) for line in lines]
    bom.status = "SEMENTARA"
    s.flush()
    log(s, "Production", f"BOM sementara {material.name} disimpan", material.code)
    return bom


def finalize_bom(s: Session, bom: Bom, sample_weight: Decimal | None = None) -> None:
    if bom.status == "FINAL":
        fail("BOM ini sudah final.")
    bom.status = "FINAL"
    bom.material.standard_weight = sample_weight or bom_weight(bom.lines)
    log(s, "Production", f"BOM {bom.material.name} disahkan menjadi final", bom.material.code)


def final_bom(s: Session, material: Material) -> Bom:
    bom = s.scalar(select(Bom).where(Bom.material_id == material.id))
    if bom is None or bom.status != "FINAL":
        fail(f"BOM {material.name} belum final. Minta R&D menyelesaikannya.")
    return bom


def requirements(s: Session, spk: Spk) -> dict[int, Decimal]:
    return {line.component_id: line.quantity * spk.quantity for line in final_bom(s, spk.material).lines}


# ---------- Kapasitas ----------
def routing_of(s: Session, material: Material) -> list[Routing]:
    return list(s.scalars(select(Routing).where(Routing.family == material.family).order_by(Routing.seq)))


def production_days(s: Session, material: Material, quantity: Decimal) -> int:
    days = [op.minutes_per_unit * quantity / 60 / op.work_center.hours_per_day
            for op in routing_of(s, material)]
    return max(1, int(max(days, default=ZERO).to_integral_value(ROUND_CEILING)))


def capacity(s: Session, weeks: int = 4) -> dict:
    today = now(s).date()
    monday = today - timedelta(days=today.weekday())
    load: dict[int, list[Decimal]] = defaultdict(lambda: [ZERO] * weeks)
    for spk in s.scalars(select(Spk).where(Spk.status.in_(OPEN_SPK[:3]))):
        week = max(0, (spk.start_date - monday).days // 7)
        if week < weeks:
            for op in routing_of(s, spk.material)[spk.ops_done:]:
                load[op.work_center_id][week] += op.minutes_per_unit * spk.quantity / 60
    centers = []
    for center in s.scalars(select(WorkCenter).order_by(WorkCenter.id)):
        limit = center.hours_per_day * WORK_DAYS
        centers.append({
            "code": center.code, "name": center.name, "capacity_hours": float(limit),
            "weeks": [{"hours": round(float(h), 1), "percent": round(float(h / limit * 100))}
                      for h in load[center.id]]})
    return {"weeks": [(monday + timedelta(weeks=i)).isoformat() for i in range(weeks)], "centers": centers}


# ---------- MRP ----------
def create_spk(s: Session, material: Material, quantity: Decimal, start: date, note: str = "") -> Spk:
    spk = Spk(number=next_number(s, "SPK"), material=material, quantity=quantity, status="DIRENCANAKAN",
              start_date=start, finish_date=start + timedelta(days=production_days(s, material, quantity)),
              note=note, created_at=now(s), ops_done=0, good_qty=ZERO, scrap_qty=ZERO, actual_weight=ZERO,
              material_cost=ZERO, material_weight=ZERO)
    s.add(spk)
    s.flush()
    return spk


def open_supply(s: Session, material: Material) -> Decimal:
    supply = sum((x.quantity - x.scrap_qty for x in s.scalars(select(Spk).where(
        Spk.material_id == material.id, Spk.status.in_(OPEN_SPK)))), ZERO)
    supply += sum((x.quantity for x in s.scalars(select(PurchaseRequisition).where(
        PurchaseRequisition.material_id == material.id,
        PurchaseRequisition.status.in_(("DIAJUKAN", "DISETUJUI"))))), ZERO)
    supply += sum((x.quantity - x.received_qty for x in s.scalars(select(PurchaseOrder).where(
        PurchaseOrder.material_id == material.id,
        PurchaseOrder.status.in_(("MENUNGGU_RILIS", "DIRILIS"))))), ZERO)
    return supply


def run_mrp(s: Session) -> dict:
    """Demand -> kebutuhan bersih -> planned order (SPK) dan PR otomatis."""
    demand: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for line in s.scalars(select(SalesLine).join(SalesOrder).where(SalesOrder.status == "MENUNGGU_STOK")):
        demand[line.material_id] += line.quantity
    for forecast in s.scalars(select(Forecast).where(Forecast.status == "AKTIF")):
        demand[forecast.material_id] += forecast.quantity
    for spk in s.scalars(select(Spk).where(Spk.status.in_(("DIRENCANAKAN", "DIRILIS")))):
        for component_id, quantity in requirements(s, spk).items():
            demand[component_id] += quantity

    today = now(s).date()
    boms = {b.material_id: b for b in s.scalars(select(Bom))}
    rows, planned, short = [], [], {}
    materials = sorted(s.scalars(select(Material)), key=lambda m: ("FG", "SC", "RM").index(m.category))
    for material in materials:
        gross, stock, supply = demand[material.id], available(s, material.id), open_supply(s, material)
        net = gross + material.min_stock - stock - supply
        if gross == 0 and net <= 0:
            continue
        row = {"material_id": material.id, "code": material.code, "name": material.name,
               "uom": material.base_uom, "gross": float(gross), "min_stock": float(material.min_stock),
               "stock": float(stock), "supply": float(supply), "net": float(max(net, ZERO)),
               "document": "", "message": "Cukup"}
        rows.append(row)
        if net <= 0:
            continue
        if material.base_uom == "pcs":
            net = net.to_integral_value(ROUND_CEILING)
        bom = boms.get(material.id)
        if material.category == "FG" or bom:
            if bom is None or bom.status != "FINAL":
                row["message"] = "BOM belum final, minta R&D menyelesaikan BOM"
                continue
            spk = create_spk(s, material, net, today, "Dibuat oleh MRP")
            planned.append(spk)
            for line in bom.lines:
                demand[line.component_id] += line.quantity * net
            row.update(document=spk.number, message="Planned order dibuat")
        else:
            pr = create_requisition(s, material.id, net, "Kekurangan hasil MRP", "MRP")
            short[material.id] = material.lead_time_days
            row.update(document=pr.number, message="PR otomatis dibuat")
    for spk in planned:  # mulai setelah material terlama tiba
        wait = max((short.get(c, 0) for c in requirements(s, spk)), default=0)
        reschedule(s, spk, today + timedelta(days=wait))
    created = [r["document"] for r in rows if r["document"]]
    log(s, "Production", f"MRP dijalankan: {len(created)} dokumen dibuat")
    return {"rows": rows, "created": created}


# ---------- SPK ----------
def reschedule(s: Session, spk: Spk, start: date) -> None:
    if spk.status not in ("DIRENCANAKAN", "DIRILIS"):
        fail("SPK yang sudah berjalan tidak dapat dijadwal ulang.")
    spk.start_date = start
    spk.finish_date = start + timedelta(days=production_days(s, spk.material, spk.quantity))


def release_spk(s: Session, spk: Spk) -> None:
    if spk.status != "DIRENCANAKAN":
        fail("Hanya planned order yang dapat dirilis.")
    promised: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for other in s.scalars(select(Spk).where(Spk.status == "DIRILIS")):
        for component_id, quantity in requirements(s, other).items():
            promised[component_id] += quantity
    missing = []
    for component_id, need in requirements(s, spk).items():
        free = on_hand(s, component_id) - promised[component_id]
        if free < need:
            component = get(s, Material, component_id, "Komponen")
            missing.append(f"{component.name} kurang {fmt(need - max(free, ZERO))} {component.base_uom}")
    if missing:
        fail("Material belum cukup: " + "; ".join(missing) + ". Jalankan MRP atau tunggu penerimaan barang.")
    spk.status = "DIRILIS"
    log(s, "Production", f"{spk.number} dirilis ke gudang dan produksi", spk.number)


def issue_material(s: Session, spk: Spk, allocations: list[dict]) -> None:
    if spk.status != "DIRILIS":
        fail("Material hanya dikeluarkan untuk SPK yang sudah dirilis.")
    entries = defaultdict(lambda: ZERO)
    for lot, location_id, quantity in check_allocations(s, allocations, requirements(s, spk)):
        move(s, spk.number, "KELUAR_SPK", lot, quantity, source=location_id)
        entries[INVENTORY[lot.material.category]] += quantity * lot.unit_cost
        spk.material_weight += quantity * lot.weight_per_unit
    # Setiap akun dibulatkan ke rupiah, jadi total WIP memakai nilai yang sudah dibulatkan.
    rounded = {account: value.quantize(Decimal("1")) for account, value in entries.items()}
    spk.material_cost = sum(rounded.values(), ZERO)
    spk.status = "DIKERJAKAN"
    post_journal(s, spk.number, f"Pemakaian material {spk.number}",
                 [(WIP, spk.material_cost, 0)] + [(a, 0, v) for a, v in rounded.items()], "PRODUKSI")
    log(s, "Production", f"Material {spk.number} dikeluarkan gudang", spk.number)


def confirm_operation(s: Session, spk: Spk, good_qty: Decimal | None = None,
                      actual_weight: Decimal | None = None) -> None:
    """Konfirmasi operasi berurutan. Operasi terakhir wajib menyertakan hasil dan berat aktual."""
    if spk.status != "DIKERJAKAN":
        fail("SPK belum dikerjakan atau sudah selesai.")
    operations = routing_of(s, spk.material)
    if spk.ops_done + 1 >= len(operations):
        if good_qty is None or actual_weight is None:
            fail("Operasi terakhir memerlukan jumlah hasil baik dan berat aktual.", 422)
        if good_qty != good_qty.to_integral_value() or not 0 < good_qty <= spk.quantity:
            fail(f"Jumlah hasil baik harus bilangan bulat 1 sampai {fmt(spk.quantity)}.", 422)
        if actual_weight * good_qty > spk.material_weight:
            fail(f"Berat hasil ({fmt(actual_weight * good_qty)} gr) melebihi berat material yang "
                 f"dikeluarkan ({fmt(spk.material_weight)} gr).")
        spk.good_qty, spk.scrap_qty = good_qty, spk.quantity - good_qty
        spk.actual_weight = actual_weight
        spk.status = "MENUNGGU_TERIMA"
    name = operations[spk.ops_done].name if operations else "Produksi"
    spk.ops_done += 1
    log(s, "Production", f"{spk.number}: operasi {name} selesai", spk.number)


def receive_output(s: Session, spk: Spk, location_id: int) -> Lot:
    """Barang jadi masuk gudang dengan nomor lot yang sama dengan nomor SPK."""
    if spk.status != "MENUNGGU_TERIMA":
        fail("Hasil produksi belum dikonfirmasi.")
    location = get(s, Location, location_id, "Lokasi")
    lot = Lot(lot_number=spk.number, material=spk.material, weight_per_unit=spk.actual_weight,
              kadar=spk.material.kadar, unit_cost=spk.material_cost / spk.good_qty, alt_per_unit=ZERO,
              source_type="SPK", source_ref=spk.number, created_at=now(s))
    s.add(lot)
    s.flush()
    move(s, spk.number, "TERIMA_PRODUKSI", lot, spk.good_qty, target=location.id)
    spk.status = "SELESAI"
    post_journal(s, spk.number, f"Hasil produksi {spk.number}",
                 [(INVENTORY[spk.material.category], spk.material_cost, 0), (WIP, 0, spk.material_cost)],
                 "PRODUKSI")
    log(s, "Inventory", f"Hasil {spk.number} ({fmt(spk.good_qty)} pcs) masuk {location.name}", spk.number)
    s.flush()
    recheck_orders(s)
    return lot


__all__ = ["bom_weight", "capacity", "confirm_operation", "create_spk", "finalize_bom",
           "issue_material", "receive_output", "release_spk", "requirements", "reschedule", "routing_of",
           "run_mrp", "save_bom"]
