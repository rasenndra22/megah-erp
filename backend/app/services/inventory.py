"""Inventory: transfer antarlokasi, pengeluaran non-produksi, dan stock opname."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ZERO, Location, Lot, Material, Stock, StockCount, StockCountLine, Transfer
from .core import (
    INVENTORY, NON_PROD, STOCK_DIFF, available, fail, find_lot, fmt, get, log, lot_on_hand, move, next_number,
    now, post_journal, reserved, stock_row,
)
from .sales import recheck_orders


def ensure_free(s: Session, lot: Lot, quantity: Decimal) -> None:
    free = min(lot_on_hand(s, lot.id) - reserved(s, lot_id=lot.id), available(s, lot.material_id))
    if quantity > free:
        fail(f"{lot.lot_number}: hanya {fmt(max(free, ZERO))} yang bebas, sisanya kosong atau dijanjikan ke pesanan.")


def request_transfer(s: Session, material_id: int, quantity: Decimal, to_location_id: int) -> Transfer:
    material = get(s, Material, material_id, "Material")
    target = get(s, Location, to_location_id, "Lokasi tujuan")
    transfer = Transfer(number=next_number(s, "TRF"), material=material, quantity=quantity, to_location=target,
                        status="DIMINTA", created_at=now(s))
    s.add(transfer)
    s.flush()
    log(s, "Inventory", f"{transfer.number}: {target.name} meminta {material.name} {fmt(quantity)}", transfer.number)
    return transfer


def send_transfer(s: Session, transfer: Transfer, lot_number: str, from_location_id: int) -> None:
    if transfer.status != "DIMINTA":
        fail("Permintaan transfer ini sudah diproses.")
    lot = find_lot(s, lot_number)
    if lot.material_id != transfer.material_id:
        fail(f"Barcode salah: {lot.lot_number} adalah {lot.material.name}, yang diminta {transfer.material.name}.")
    if from_location_id == transfer.to_location_id:
        fail("Lokasi asal dan tujuan harus berbeda.", 422)
    ensure_free(s, lot, transfer.quantity)
    transfer.lot, transfer.from_location = lot, get(s, Location, from_location_id, "Lokasi asal")
    transfer.status = "DALAM_PERJALANAN"
    move(s, transfer.number, "TRANSFER_KIRIM", lot, transfer.quantity, source=from_location_id)
    log(s, "Inventory", f"{transfer.number} dikirim ke {transfer.to_location.name}", transfer.number)


def receive_transfer(s: Session, transfer: Transfer, lot_number: str) -> None:
    if transfer.status != "DALAM_PERJALANAN":
        fail("Transfer ini tidak sedang dalam perjalanan.")
    if find_lot(s, lot_number).id != transfer.lot_id:
        fail(f"Barcode tidak sesuai. Barang yang dikirim adalah {transfer.lot.lot_number}.")
    move(s, transfer.number, "TRANSFER_TERIMA", transfer.lot, transfer.quantity, target=transfer.to_location_id)
    transfer.status = "DITERIMA"
    log(s, "Inventory", f"{transfer.number} diterima {transfer.to_location.name}", transfer.number)
    s.flush()
    recheck_orders(s)


def cancel_transfer(s: Session, transfer: Transfer) -> None:
    if transfer.status != "DIMINTA":
        fail("Hanya permintaan yang belum dikirim yang dapat dibatalkan.")
    transfer.status = "BATAL"


def issue_other(s: Session, lot: Lot, location_id: int, quantity: Decimal, reason: str) -> str:
    ensure_free(s, lot, quantity)
    reference = next_number(s, "GI")
    move(s, reference, "KELUAR_LAIN", lot, quantity, source=location_id, note=reason)
    value = quantity * lot.unit_cost
    post_journal(s, reference, f"Pengeluaran non-produksi: {reason}"[:200],
                 [(NON_PROD, value, 0), (INVENTORY[lot.material.category], 0, value)])
    log(s, "Inventory", f"{reference}: {lot.lot_number} keluar {fmt(quantity)} ({reason})"[:240], lot.lot_number)
    return reference


def create_count(s: Session, location_id: int) -> StockCount:
    location = get(s, Location, location_id, "Lokasi")
    if s.scalar(select(StockCount.id).where(StockCount.location_id == location_id, StockCount.status != "DIPOSTING")):
        fail(f"Masih ada opname berjalan di {location.name}.")
    stocks = s.scalars(select(Stock).where(Stock.location_id == location_id, Stock.quantity > 0)).all()
    if not stocks:
        fail(f"Tidak ada stok di {location.name}.")
    count = StockCount(number=next_number(s, "OPN"), location=location, status="DIHITUNG", created_at=now(s),
                       lines=[StockCountLine(lot=x.lot, system_qty=x.quantity) for x in stocks])
    s.add(count)
    s.flush()
    log(s, "Inventory", f"Opname {count.number} dimulai di {location.name}", count.number)
    return count


def submit_count(s: Session, count: StockCount, results: dict[int, Decimal]) -> None:
    if count.status != "DIHITUNG":
        fail("Hasil hitung sudah dikirim.")
    for line in count.lines:
        if line.id not in results:
            fail(f"{line.lot.lot_number} belum dihitung.", 422)
        row = stock_row(s, line.lot_id, count.location_id)
        line.system_qty = row.quantity if row else ZERO  # bandingkan dengan stok saat hasil dikirim
        line.counted_qty = results[line.id]
    count.status = "MENUNGGU_PERSETUJUAN"
    log(s, "Inventory", f"Hasil hitung {count.number} menunggu persetujuan", count.number)


def approve_count(s: Session, count: StockCount, approve: bool) -> None:
    if count.status != "MENUNGGU_PERSETUJUAN":
        fail("Opname ini tidak menunggu persetujuan.")
    if not approve:
        count.status = "DIHITUNG"
        log(s, "Inventory", f"{count.number} dikembalikan untuk dihitung ulang", count.number)
        return
    for line in count.lines:
        row = stock_row(s, line.lot_id, count.location_id)
        # Yang diposting adalah selisihnya, sehingga transaksi setelah penghitungan tidak hilang.
        difference = line.counted_qty - line.system_qty
        if difference == 0:
            continue
        if (row.quantity if row else ZERO) + difference < 0:
            fail(f"Stok {line.lot.lot_number} sudah berubah sejak dihitung. Minta hitung ulang.")
        place = {"target": count.location_id} if difference > 0 else {"source": count.location_id}
        move(s, count.number, "SELISIH_OPNAME", line.lot, abs(difference), **place)
        value, account = abs(difference) * line.lot.unit_cost, INVENTORY[line.lot.material.category]
        entries = ([(account, value, 0), (STOCK_DIFF, 0, value)] if difference > 0
                   else [(STOCK_DIFF, value, 0), (account, 0, value)])
        post_journal(s, count.number, f"Selisih opname {line.lot.lot_number}", entries, count.location.code)
    count.status = "DIPOSTING"
    log(s, "Inventory", f"Selisih {count.number} disetujui dan diposting", count.number)
    s.flush()
    recheck_orders(s)


__all__ = ["approve_count", "cancel_transfer", "create_count", "issue_other", "receive_transfer",
           "request_transfer", "send_transfer", "submit_count"]
