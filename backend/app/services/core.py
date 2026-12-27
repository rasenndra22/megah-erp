"""Fungsi dasar: penomoran, stok, jurnal otomatis, dan log aktivitas."""
from collections import defaultdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    ZERO, Activity, Counter, Journal, JournalItem, Location, Lot, Material, Movement,
    SalesLine, SalesOrder, Stock,
)

# Akun yang dipakai jurnal otomatis (account determination).
CASH, AR = "1100", "1200"
INVENTORY = {"RM": "1310", "SC": "1310", "FG": "1330"}
WIP, AP, GRIR, TAX_OUT, EQUITY = "1320", "2100", "2110", "2200", "3100"
REVENUE, COGS, PRICE_DIFF, STOCK_DIFF, NON_PROD = "4100", "5100", "5200", "5300", "5400"


def fail(message: str, code: int = 409):
    raise HTTPException(status_code=code, detail=message)


def now(s: Session) -> datetime:
    """Waktu transaksi. Pemuat dataset mengisi `info['now']` dengan tanggal historis."""
    return s.info.get("now") or datetime.now().replace(microsecond=0)


def get(s: Session, model, entity_id, label: str):
    row = s.get(model, entity_id) if entity_id is not None else None
    if row is None:
        fail(f"{label} tidak ditemukan.", 404)
    return row


def next_number(s: Session, prefix: str) -> str:
    key = f"{prefix}-{now(s):%y%m}"
    counter = s.get(Counter, key, with_for_update=True)
    if counter is None:
        counter = Counter(key=key, value=0)
        s.add(counter)
    counter.value += 1
    s.flush()
    return f"{key}-{counter.value:03d}"


def rupiah(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("1"), ROUND_HALF_UP)


def fmt(value: Decimal) -> str:
    text = f"{Decimal(value):,.3f}".rstrip("0").rstrip(".")
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def log(s: Session, module: str, text: str, reference: str = "") -> None:
    s.add(Activity(role=s.info.get("role", "SISTEM"), module=module, text=text,
                   reference=reference, created_at=now(s)))


def post_journal(s: Session, ref: str, description: str, entries: list[tuple], area: str = "HO") -> None:
    """entries: (akun, debit, kredit). Jurnal harus seimbang."""
    rows = [(a, rupiah(d), rupiah(c)) for a, d, c in entries]
    rows = [r for r in rows if r[1] or r[2]]
    if not rows:
        return
    if sum(r[1] for r in rows) != sum(r[2] for r in rows):
        fail(f"Jurnal {ref} tidak seimbang.", 500)
    s.add(Journal(
        number=next_number(s, "JV"), posted_at=now(s), business_area=area, ref_number=ref,
        description=description,
        items=[JournalItem(account_code=a, debit=d, credit=c) for a, d, c in rows],
    ))


# ---------- Stok ----------
def stock_row(s: Session, lot_id: int, location_id: int) -> Stock | None:
    return s.scalar(select(Stock).where(Stock.lot_id == lot_id, Stock.location_id == location_id)
                    .with_for_update())


def add_stock(s: Session, lot: Lot, location_id: int, quantity: Decimal) -> None:
    row = stock_row(s, lot.id, location_id)
    if row is None:
        row = Stock(lot_id=lot.id, location_id=location_id, quantity=ZERO)
        s.add(row)
    row.quantity += quantity
    s.flush()


def take_stock(s: Session, lot: Lot, location_id: int, quantity: Decimal) -> None:
    row = stock_row(s, lot.id, location_id)
    on_hand = row.quantity if row else ZERO
    if on_hand < quantity:
        place = get(s, Location, location_id, "Lokasi")
        fail(f"Stok {lot.lot_number} di {place.name} hanya {fmt(on_hand)}, diminta {fmt(quantity)}.")
    row.quantity -= quantity
    s.flush()


def move(s: Session, ref: str, kind: str, lot: Lot, quantity: Decimal,
         source: int | None = None, target: int | None = None, note: str = "") -> None:
    if source:
        take_stock(s, lot, source, quantity)
    if target:
        add_stock(s, lot, target, quantity)
    s.add(Movement(reference=ref, movement_type=kind, lot_id=lot.id, quantity=quantity,
                   from_location_id=source, to_location_id=target, note=note, created_at=now(s)))


def on_hand(s: Session, material_id: int) -> Decimal:
    total = s.scalar(select(func.sum(Stock.quantity)).join(Lot).where(Lot.material_id == material_id))
    return Decimal(total or 0)


def lot_on_hand(s: Session, lot_id: int) -> Decimal:
    return Decimal(s.scalar(select(func.sum(Stock.quantity)).where(Stock.lot_id == lot_id)) or 0)


def reserved(s: Session, material_id: int | None = None, lot_id: int | None = None,
             exclude_order: int = 0) -> Decimal:
    """Jumlah yang sudah dijanjikan ke pesanan SIAP_KIRIM."""
    query = select(func.sum(SalesLine.quantity)).join(SalesOrder).where(
        SalesOrder.status == "SIAP_KIRIM", SalesOrder.id != exclude_order)
    if material_id:
        query = query.where(SalesLine.material_id == material_id)
    if lot_id:
        query = query.where(SalesLine.lot_id == lot_id)
    return Decimal(s.scalar(query) or 0)


def available(s: Session, material_id: int) -> Decimal:
    return on_hand(s, material_id) - reserved(s, material_id)


def find_lot(s: Session, code: str) -> Lot:
    lot = s.scalar(select(Lot).where(func.upper(Lot.lot_number) == code.strip().upper()))
    if lot is None:
        fail(f"Barcode {code.strip() or '(kosong)'} tidak dikenal.", 404)
    return lot


def check_allocations(s: Session, allocations: list[dict], needs: dict[int, Decimal]) -> list[tuple]:
    """Cocokkan barang yang dipindai dengan kebutuhan per material."""
    picked: dict[int, Decimal] = defaultdict(lambda: ZERO)
    rows = []
    for item in allocations:
        lot = get(s, Lot, item["lot_id"], "Lot")
        if lot.material_id not in needs:
            fail(f"Barcode {lot.lot_number} ({lot.material.name}) bukan bagian dari dokumen ini.")
        quantity = Decimal(str(item["quantity"]))
        picked[lot.material_id] += quantity
        rows.append((lot, item["location_id"], quantity))
    for material_id, need in needs.items():
        if abs(picked[material_id] - need) > Decimal("0.0005"):
            material = get(s, Material, material_id, "Material")
            fail(f"{material.name}: dipindai {fmt(picked[material_id])} dari {fmt(need)} {material.base_uom}.")
    return rows


def auto_allocate(s: Session, needs: dict[int, Decimal], lots: dict[int, int] | None = None,
                  prefer: int = 0) -> list[dict]:
    """Pilih lokasi `prefer` lalu lot tertua; dipakai pemuat dataset."""
    result = []
    for material_id, need in needs.items():
        query = select(Stock).join(Lot).where(Lot.material_id == material_id, Stock.quantity > 0)
        if lots and material_id in lots:
            query = query.where(Lot.id == lots[material_id])
        for row in s.scalars(query.order_by(Stock.location_id != prefer, Lot.id, Stock.location_id)).all():
            quantity = min(row.quantity, need)
            if quantity > 0:
                result.append({"lot_id": row.lot_id, "location_id": row.location_id, "quantity": quantity})
                need -= quantity
    return result
