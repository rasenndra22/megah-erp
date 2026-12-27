import { ScanLine, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { request, type Receipt, type ScanResult, type Stock } from '../api'
import { can, useApp, useData } from '../context'
import { dateTime, num, rp } from '../format'
import { Modal, Panel } from '../ui'

const TAX = 0.011

export function Cashier() {
  const { role, locations, customers, send, notify } = useApp()
  const { data: stocks } = useData<Stock[]>('inventory/stock')
  const stores = locations.filter((x) => !['GUDANG', 'PRODUKSI'].includes(x.location_type))
  const [chosen, setChosen] = useState(0)
  const [customer, setCustomer] = useState(0)
  const [method, setMethod] = useState('TUNAI')
  const [code, setCode] = useState('')
  const [cart, setCart] = useState<{ item: ScanResult; quantity: number }[]>([])
  const [receipt, setReceipt] = useState<Receipt | null>(null)
  const [busy, setBusy] = useState(false)
  const store = chosen || stores[0]?.id || 0
  const buyer = customer || customers[0]?.id || 0
  const here = (stocks ?? []).filter((x) => x.location_id === store && x.category === 'FG')
  const inStore = (lot: string) => here.find((x) => x.lot === lot)?.quantity ?? 0
  const subtotal = cart.reduce((total, x) => total + x.item.unit_price * x.quantity, 0)
  const tax = Math.round(subtotal * TAX)

  if (!can(role, ['SALES'])) {
    return <Panel title="Kasir"><p className="empty">Kasir dikerjakan Sales Toko. Ganti peran di kanan atas untuk mencobanya.</p></Panel>
  }

  const add = async (barcode: string) => {
    try {
      const item = await request<ScanResult>(`sales/scan/${encodeURIComponent(barcode.trim() || '-')}`, role)
      const used = cart.find((x) => x.item.lot_number === item.lot_number)?.quantity ?? 0
      if (used + 1 > inStore(item.lot_number)) {
        return notify(`${item.lot_number}: stok di toko ini hanya ${num(inStore(item.lot_number))}.`, true)
      }
      setCart(used
        ? cart.map((x) => (x.item.lot_number === item.lot_number ? { ...x, quantity: used + 1 } : x))
        : [...cart, { item, quantity: 1 }])
    } catch (error) {
      notify((error as Error).message, true)
    }
  }
  const scan = (event: FormEvent) => { event.preventDefault(); void add(code); setCode('') }
  const pay = async () => {
    setBusy(true)
    const result = await send<Receipt>('sales/orders', {
      mode: 'pos', customer_id: buyer, location_id: store, payment_method: method,
      lines: cart.map((x) => ({ lot_number: x.item.lot_number, quantity: x.quantity })),
    }, 'Penjualan tersimpan. Stok dan jurnal sudah diperbarui')
    setBusy(false)
    if (result) { setReceipt(result); setCart([]) }
  }

  return (
    <div className="split cashier">
      <Panel title="Scan barang" hint="Harga dihitung dari berat barang × harga logam hari ini + ongkos pembuatan.">
        <div className="inline-fields">
          <label className="field"><span>Lokasi jual</span>
            <select value={store} onChange={(event) => { setChosen(Number(event.target.value)); setCart([]) }}>
              {stores.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select></label>
          <label className="field"><span>Customer</span>
            <select value={buyer} onChange={(event) => setCustomer(Number(event.target.value))}>
              {customers.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select></label>
        </div>
        <form className="scan-bar" onSubmit={scan}>
          <ScanLine size={20} aria-hidden />
          <input autoFocus aria-label="Barcode barang" placeholder="Scan atau ketik barcode, lalu Enter" value={code}
            onChange={(event) => setCode(event.target.value)} />
          <button type="submit" className="button secondary">Tambah</button>
        </form>
        <p className="muted pad">Barang di lokasi ini. Klik untuk memasukkannya tanpa alat scan.</p>
        <div className="chips pad">
          {here.map((x) => (
            <button key={x.lot_id} type="button" className="chip" onClick={() => void add(x.lot)}>
              <b>{x.lot}</b> {x.material}, {num(x.weight)} gr, sisa {num(x.quantity)}
            </button>
          ))}
          {stocks && here.length === 0 && <span>Belum ada barang jadi di lokasi ini. Minta transfer lewat Inventory.</span>}
        </div>
      </Panel>
      <Panel title="Keranjang">
        {cart.length === 0 ? <p className="empty">Scan barang untuk mulai.</p> : (
          <ul className="cart">
            {cart.map(({ item, quantity }) => (
              <li key={item.lot_number}>
                <div><strong>{item.material}</strong>
                  <small>{num(item.weight_gram)} gr × {rp(item.price_per_gram)} + ongkos {rp(item.making_charge)}</small></div>
                <span>{quantity} × {rp(item.unit_price)}</span>
                <button type="button" className="icon-button" aria-label={`Hapus ${item.material}`}
                  onClick={() => setCart(cart.filter((x) => x.item !== item))}><Trash2 size={16} /></button>
              </li>
            ))}
          </ul>
        )}
        <dl className="totals">
          <div><dt>Subtotal</dt><dd>{rp(subtotal)}</dd></div>
          <div><dt>PPN 1,1%</dt><dd>{rp(tax)}</dd></div>
          <div className="grand"><dt>Total</dt><dd>{rp(subtotal + tax)}</dd></div>
        </dl>
        <div className="pay">
          <label className="field"><span>Pembayaran</span>
            <select value={method} onChange={(event) => setMethod(event.target.value)}>
              <option value="TUNAI">Tunai</option><option value="KARTU">Kartu</option>
              <option value="TRANSFER">Transfer</option><option value="KREDIT">Kredit (masuk piutang)</option>
            </select></label>
          <button type="button" className="button primary" disabled={!cart.length || busy} onClick={() => void pay()}>
            {busy ? 'Memproses…' : 'Bayar'}
          </button>
        </div>
      </Panel>
      {receipt && <ReceiptModal receipt={receipt} onClose={() => setReceipt(null)} />}
    </div>
  )
}

function ReceiptModal({ receipt, onClose }: { receipt: Receipt; onClose: () => void }) {
  return (
    <Modal title="Nota penjualan" onClose={onClose}>
      <div className="receipt printable">
        <strong>PT Megah Abadi</strong>
        <p>{receipt.location}, {dateTime(receipt.created_at)}<br />{receipt.billing} · {receipt.number}<br />{receipt.customer}</p>
        <ul>{receipt.lines.map((x) => (
          <li key={x.lot}><span>{x.material} ({num(x.weight_gram)} gr) × {num(x.quantity)}</span><b>{rp(x.unit_price * x.quantity)}</b></li>
        ))}</ul>
        <ul><li><span>PPN</span><b>{rp(receipt.tax)}</b></li>
          <li><span>Total</span><b>{rp(receipt.grand_total)}</b></li>
          <li><span>Status</span><b>{receipt.status === 'LUNAS' ? 'Lunas' : 'Belum dibayar'}</b></li></ul>
      </div>
      <footer>
        <button type="button" className="button secondary" onClick={onClose}>Transaksi baru</button>
        <button type="button" className="button primary" onClick={() => window.print()}>Cetak nota</button>
      </footer>
    </Modal>
  )
}
