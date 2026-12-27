from fastapi import APIRouter
from sqlalchemy import select

from ..deps import Db, allow
from ..models import Movement, Stock, StockCount, Transfer
from ..schemas import CountIn, Decision, IssueIn, LocationIn, ScanIn, SendIn, TransferIn
from ..services import inventory
from ..services.core import find_lot, get

router = APIRouter(prefix="/api/inventory", tags=["Inventory Management"])


@router.get("/stock")
def stock(s: Db):
    rows = s.scalars(select(Stock).where(Stock.quantity > 0).order_by(Stock.id)).all()
    return [{"lot_id": x.lot_id, "lot": x.lot.lot_number, "material_id": x.lot.material_id,
             "code": x.lot.material.code, "material": x.lot.material.name, "category": x.lot.material.category,
             "family": x.lot.material.family, "location_id": x.location_id, "location": x.location.name,
             "location_type": x.location.location_type, "quantity": float(x.quantity),
             "uom": x.lot.material.base_uom, "alt_uom": x.lot.material.alt_uom,
             "alt_quantity": float(x.quantity * x.lot.alt_per_unit) if x.lot.alt_per_unit else None,
             "weight": float(x.lot.weight_per_unit), "kadar": x.lot.kadar,
             "value": float(x.quantity * x.lot.unit_cost), "source": x.lot.source_ref or "Saldo awal"} for x in rows]


@router.get("/movements")
def movements(s: Db):
    rows = s.scalars(select(Movement).order_by(Movement.id.desc()).limit(200))
    return [{"id": x.id, "reference": x.reference, "type": x.movement_type, "lot": x.lot.lot_number,
             "material": x.lot.material.name, "quantity": float(x.quantity), "uom": x.lot.material.base_uom,
             "from": x.from_location.name if x.from_location else "", "note": x.note,
             "to": x.to_location.name if x.to_location else "", "created_at": x.created_at} for x in rows]


@router.post("/issues", status_code=201, dependencies=[allow("GUDANG")])
def issue(body: IssueIn, s: Db):
    number = inventory.issue_other(s, find_lot(s, body.lot_number), body.location_id, body.quantity, body.reason)
    s.commit()
    return {"number": number}


@router.get("/transfers")
def list_transfers(s: Db):
    return [{"id": x.id, "number": x.number, "material_id": x.material_id, "material": x.material.name,
             "uom": x.material.base_uom, "quantity": float(x.quantity), "lot": x.lot.lot_number if x.lot else None,
             "from": x.from_location.name if x.from_location else None, "to": x.to_location.name,
             "to_location_id": x.to_location_id, "status": x.status, "created_at": x.created_at}
            for x in s.scalars(select(Transfer).order_by(Transfer.id.desc()))]


@router.post("/transfers", status_code=201, dependencies=[allow("SALES", "PPIC", "GUDANG")])
def request_transfer(body: TransferIn, s: Db):
    transfer = inventory.request_transfer(s, body.material_id, body.quantity, body.to_location_id)
    s.commit()
    return {"number": transfer.number}


@router.post("/transfers/{transfer_id}/send", dependencies=[allow("GUDANG")])
def send(transfer_id: int, body: SendIn, s: Db):
    inventory.send_transfer(s, get(s, Transfer, transfer_id, "Transfer"), body.lot_number, body.from_location_id)
    s.commit()
    return {"ok": True}


@router.post("/transfers/{transfer_id}/receive", dependencies=[allow("SALES", "GUDANG", "PRODUKSI")])
def receive(transfer_id: int, body: ScanIn, s: Db):
    inventory.receive_transfer(s, get(s, Transfer, transfer_id, "Transfer"), body.lot_number)
    s.commit()
    return {"ok": True}


@router.post("/transfers/{transfer_id}/cancel", dependencies=[allow("SALES", "PPIC", "GUDANG")])
def cancel(transfer_id: int, s: Db):
    inventory.cancel_transfer(s, get(s, Transfer, transfer_id, "Transfer"))
    s.commit()
    return {"ok": True}


@router.get("/counts")
def list_counts(s: Db):
    return [{"id": x.id, "number": x.number, "location": x.location.name, "status": x.status,
             "created_at": x.created_at,
             "lines": [{"id": y.id, "lot": y.lot.lot_number, "material": y.lot.material.name,
                        "uom": y.lot.material.base_uom,
                        # Petugas menghitung tanpa melihat angka sistem.
                        "system": None if x.status == "DIHITUNG" else float(y.system_qty),
                        "counted": None if y.counted_qty is None else float(y.counted_qty)} for y in x.lines]}
            for x in s.scalars(select(StockCount).order_by(StockCount.id.desc()))]


@router.post("/counts", status_code=201, dependencies=[allow("GUDANG")])
def create_count(body: LocationIn, s: Db):
    count = inventory.create_count(s, body.location_id)
    s.commit()
    return {"number": count.number}


@router.post("/counts/{count_id}/submit", dependencies=[allow("GUDANG")])
def submit(count_id: int, body: CountIn, s: Db):
    inventory.submit_count(s, get(s, StockCount, count_id, "Opname"), body.results)
    s.commit()
    return {"ok": True}


@router.post("/counts/{count_id}/decide", dependencies=[allow("MANAGER")])
def decide(count_id: int, body: Decision, s: Db):
    inventory.approve_count(s, get(s, StockCount, count_id, "Opname"), body.approve)
    s.commit()
    return {"ok": True}
