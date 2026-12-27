from fastapi import APIRouter
from sqlalchemy import select

from ..deps import Db, allow
from ..models import Bom, Forecast, Material, Spk
from ..schemas import (
    Allocations, BomIn, FinalizeIn, ForecastIn, LocationIn, OperationIn, ScheduleIn, SpkIn,
)
from ..services import production
from ..services.core import fail, get, log, now

router = APIRouter(prefix="/api/production", tags=["Plan to Produce"])


@router.get("/boms")
def list_boms(s: Db):
    boms = {b.material_id: b for b in s.scalars(select(Bom))}
    result = []
    for m in s.scalars(select(Material).where(Material.category != "RM").order_by(Material.code)):
        bom = boms.get(m.id)
        if m.category == "SC" and bom is None:
            continue  # komponen yang dibeli jadi
        lines = bom.lines if bom else []
        result.append({
            "id": bom.id if bom else None, "material_id": m.id, "code": m.code, "name": m.name,
            "family": m.family, "status": bom.status if bom else "BELUM_ADA",
            "weight": float(production.bom_weight(lines)), "standard_weight": float(m.standard_weight),
            "routing": [{"name": r.name, "work_center": r.work_center.name, "minutes": float(r.minutes_per_unit)}
                        for r in production.routing_of(s, m)],
            "lines": [{"component_id": x.component_id, "component": x.component.name, "uom": x.component.base_uom,
                       "quantity": float(x.quantity), "weight": float(x.quantity * x.component.standard_weight)}
                      for x in lines]})
    return result


@router.post("/boms", dependencies=[allow("RND")])
def save_bom(body: BomIn, s: Db):
    production.save_bom(s, body.material_id, [x.model_dump() for x in body.lines])
    s.commit()
    return {"ok": True}


@router.post("/boms/{bom_id}/finalize", dependencies=[allow("RND")])
def finalize(bom_id: int, body: FinalizeIn, s: Db):
    production.finalize_bom(s, get(s, Bom, bom_id, "BOM"), body.sample_weight)
    s.commit()
    return {"ok": True}


@router.get("/forecasts")
def list_forecasts(s: Db):
    return [{"id": f.id, "material": f.material.name, "quantity": float(f.quantity), "created_at": f.created_at}
            for f in s.scalars(select(Forecast).where(Forecast.status == "AKTIF"))]


@router.post("/forecasts", status_code=201, dependencies=[allow("PPIC", "SALES")])
def add_forecast(body: ForecastIn, s: Db):
    material = get(s, Material, body.material_id, "Produk")
    if material.category != "FG":
        fail("Forecast hanya untuk barang jadi.", 422)
    s.add(Forecast(material=material, quantity=body.quantity, status="AKTIF", created_at=now(s)))
    log(s, "Production", f"Forecast {material.name} ditambahkan", material.code)
    s.commit()
    return {"ok": True}


@router.post("/forecasts/{forecast_id}/close", dependencies=[allow("PPIC", "SALES")])
def close_forecast(forecast_id: int, s: Db):
    get(s, Forecast, forecast_id, "Forecast").status = "DITUTUP"
    s.commit()
    return {"ok": True}


@router.post("/mrp", dependencies=[allow("PPIC")])
def mrp(s: Db):
    result = production.run_mrp(s)
    s.commit()
    return result


@router.get("/capacity")
def capacity(s: Db):
    return production.capacity(s)


@router.get("/spk")
def list_spk(s: Db):
    result = []
    for x in s.scalars(select(Spk).order_by(Spk.id.desc())):
        needs = []
        if x.status in ("DIRENCANAKAN", "DIRILIS"):
            for material_id, quantity in production.requirements(s, x).items():
                m = get(s, Material, material_id, "Komponen")
                needs.append({"material_id": m.id, "material": m.name, "uom": m.base_uom, "quantity": float(quantity)})
        good_weight = x.actual_weight * x.good_qty
        result.append({
            "id": x.id, "number": x.number, "material": x.material.name, "uom": x.material.base_uom,
            "quantity": float(x.quantity), "status": x.status, "start_date": x.start_date,
            "finish_date": x.finish_date, "ops_done": x.ops_done, "note": x.note, "needs": needs,
            "operations": [r.name for r in production.routing_of(s, x.material)],
            "good_qty": float(x.good_qty), "scrap_qty": float(x.scrap_qty),
            "standard_weight": float(x.material.standard_weight), "actual_weight": float(x.actual_weight),
            "material_weight": float(x.material_weight), "material_cost": float(x.material_cost),
            "loss_gram": float(x.material_weight - good_weight) if x.good_qty else None,
            "late": x.status != "SELESAI" and x.finish_date < now(s).date()})
    return result


@router.post("/spk", status_code=201, dependencies=[allow("PPIC")])
def create_spk(body: SpkIn, s: Db):
    material = get(s, Material, body.material_id, "Produk")
    production.final_bom(s, material)
    if material.base_uom == "pcs" and body.quantity != body.quantity.to_integral_value():
        fail("Jumlah SPK harus bilangan bulat.", 422)
    spk = production.create_spk(s, material, body.quantity, body.start_date, "Dibuat manual")
    log(s, "Production", f"{spk.number} direncanakan", spk.number)
    s.commit()
    return {"number": spk.number}


@router.post("/spk/{spk_id}/schedule", dependencies=[allow("PPIC")])
def schedule(spk_id: int, body: ScheduleIn, s: Db):
    spk = get(s, Spk, spk_id, "SPK")
    production.reschedule(s, spk, body.start_date)
    log(s, "Production", f"{spk.number} dijadwalkan mulai {body.start_date:%d/%m/%Y}", spk.number)
    s.commit()
    return {"number": spk.number}


@router.post("/spk/{spk_id}/release", dependencies=[allow("PPIC")])
def release(spk_id: int, s: Db):
    production.release_spk(s, get(s, Spk, spk_id, "SPK"))
    s.commit()
    return {"ok": True}


@router.post("/spk/{spk_id}/cancel", dependencies=[allow("PPIC")])
def cancel(spk_id: int, s: Db):
    spk = get(s, Spk, spk_id, "SPK")
    if spk.status not in ("DIRENCANAKAN", "DIRILIS"):
        fail("SPK yang sudah memakai material tidak dapat dibatalkan.")
    spk.status = "BATAL"
    log(s, "Production", f"{spk.number} dibatalkan", spk.number)
    s.commit()
    return {"ok": True}


@router.post("/spk/{spk_id}/issue", dependencies=[allow("GUDANG")])
def issue(spk_id: int, body: Allocations, s: Db):
    production.issue_material(s, get(s, Spk, spk_id, "SPK"), body.rows())
    s.commit()
    return {"ok": True}


@router.post("/spk/{spk_id}/operation", dependencies=[allow("PRODUKSI")])
def operation(spk_id: int, body: OperationIn, s: Db):
    production.confirm_operation(s, get(s, Spk, spk_id, "SPK"), body.good_qty, body.actual_weight)
    s.commit()
    return {"ok": True}


@router.post("/spk/{spk_id}/receive", dependencies=[allow("GUDANG")])
def receive(spk_id: int, body: LocationIn, s: Db):
    lot = production.receive_output(s, get(s, Spk, spk_id, "SPK"), body.location_id)
    s.commit()
    return {"number": lot.lot_number, "lot_number": lot.lot_number}
