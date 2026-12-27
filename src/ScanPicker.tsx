import { ScanLine, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { Allocation, Need, Stock } from './api'
import { useApp, useData } from './context'
import { num } from './format'
import { Modal } from './ui'

const round = (value: number) => Math.round(value * 1000) / 1000

/** Pengambilan barang dengan scan barcode sampai semua kebutuhan dokumen terpenuhi. */
export function ScanPicker({ title, needs, submit, onSubmit, onClose }: {
  title: string; needs: Need[]; submit: string
  onSubmit: (rows: Allocation[]) => Promise<boolean>; onClose: () => void
}) {
  const { notify } = useApp()
  const { data } = useData<Stock[]>('inventory/stock')
  const [code, setCode] = useState('')
  const [picks, setPicks] = useState<{ stock: Stock; quantity: number }[]>([])
  const [busy, setBusy] = useState(false)
  const stocks = data ?? []
  const matches = (need: Need, stock: Stock) =>
    stock.material_id === need.material_id && (!need.lot_id || need.lot_id === stock.lot_id)
  const picked = (need: Need) =>
    round(picks.filter((p) => matches(need, p.stock)).reduce((total, p) => total + p.quantity, 0))
  const complete = needs.every((need) => picked(need) === round(need.quantity))
  const same = (a: Stock, b: Stock) => a.lot_id === b.lot_id && a.location_id === b.location_id

  const add = (stock: Stock) => {
    const need = needs.find((x) => matches(x, stock) && picked(x) < x.quantity) ?? needs.find((x) => matches(x, stock))
    if (!need) return notify(`Barcode salah: ${stock.lot} (${stock.material}) tidak diminta dokumen ini.`, true)
    const used = picks.find((p) => same(p.stock, stock))?.quantity ?? 0
    const take = round(Math.min(need.quantity - picked(need), stock.quantity - used))
    if (take <= 0) return notify(`${stock.material} sudah cukup atau stok lot ini habis.`, true)
    setPicks(used
      ? picks.map((p) => (same(p.stock, stock) ? { ...p, quantity: round(p.quantity + take) } : p))
      : [...picks, { stock, quantity: take }])
  }
  const scan = (event: FormEvent) => {
    event.preventDefault()
    const rows = stocks.filter((x) => x.lot.toUpperCase() === code.trim().toUpperCase())
    if (rows.length === 0) notify(`Barcode ${code.trim() || '(kosong)'} tidak ada di stok.`, true)
    else add(rows.find((x) => !picks.some((p) => same(p.stock, x) && p.quantity >= x.quantity)) ?? rows[0])
    setCode('')
  }
  const save = async () => {
    setBusy(true)
    const done = await onSubmit(picks.map((p) => ({
      lot_id: p.stock.lot_id, location_id: p.stock.location_id, quantity: p.quantity,
    })))
    setBusy(false)
    if (done) onClose()
  }

  return (
    <Modal title={title} wide onClose={onClose}>
      <form className="scan-bar" onSubmit={scan}>
        <ScanLine size={20} aria-hidden />
        <input autoFocus aria-label="Barcode" value={code} onChange={(event) => setCode(event.target.value)}
          placeholder="Scan atau ketik barcode, lalu Enter" />
        <button type="submit" className="button secondary">Tambah</button>
      </form>
      <div className="modal-body">
        {needs.map((need, index) => {
          const done = picked(need) === round(need.quantity)
          return (
            <div key={index} className="need">
              <div className="need-head">
                <strong>{need.material}</strong>
                <span className={done ? 'pill good' : 'pill wait'}>{num(picked(need))} / {num(need.quantity)} {need.uom}</span>
              </div>
              <div className="chips">
                {stocks.filter((x) => matches(need, x)).slice(0, 8).map((x) => (
                  <button key={`${x.lot_id}-${x.location_id}`} type="button" className="chip" onClick={() => add(x)}>
                    <b>{x.lot}</b> {x.location}, {num(x.quantity)} {x.uom}
                  </button>
                ))}
                {data && !stocks.some((x) => matches(need, x)) && <span className="bad-text">Tidak ada stok.</span>}
              </div>
            </div>
          )
        })}
        {picks.length > 0 && (
          <table className="picks">
            <thead><tr><th>Barang yang diambil</th><th>Lokasi</th><th>Jumlah</th><th aria-label="Hapus" /></tr></thead>
            <tbody>
              {picks.map((p, index) => (
                <tr key={`${p.stock.lot_id}-${p.stock.location_id}`}>
                  <td>{p.stock.lot}</td><td>{p.stock.location}</td>
                  <td><input type="number" min="0.001" step="any" max={p.stock.quantity} aria-label={`Jumlah ${p.stock.lot}`}
                    value={p.quantity} onChange={(event) => setPicks(picks.map((x, i) =>
                      i === index ? { ...x, quantity: Number(event.target.value) } : x))} /> {p.stock.uom}</td>
                  <td><button type="button" className="icon-button" aria-label={`Hapus ${p.stock.lot}`}
                    onClick={() => setPicks(picks.filter((_, i) => i !== index))}><Trash2 size={16} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <footer>
        <span className="muted">Tidak punya alat scan? Klik salah satu barcode di atas.</span>
        <button type="button" className="button primary" disabled={!complete || busy} onClick={save}>{submit}</button>
      </footer>
    </Modal>
  )
}
