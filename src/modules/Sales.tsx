import { Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { Delivery, Order } from '../api'
import { ScanPicker } from '../ScanPicker'
import { useApp, useData } from '../context'
import { date, num, rp } from '../format'
import { Act, DocLink, Modal, Panel, Pill, Table, type Column } from '../ui'
import { Cashier } from './Cashier'

export function Sales({ tab }: { tab: string }) {
  if (tab === 'cashier') return <Cashier />
  return tab === 'shipping' ? <Shipping /> : <Orders />
}

const items = (order: Order) => order.lines.map((x) => `${x.material} × ${num(x.quantity)}`).join(', ')
const base: Column<Order>[] = [
  { head: 'Nomor', cell: (x) => <DocLink code={x.number} /> },
  { head: 'Tanggal', cell: (x) => date(x.created_at) },
  { head: 'Customer', cell: (x) => <>{x.customer}<small>{x.location}</small></> },
  { head: 'Barang', cell: (x) => <>{items(x)}{x.note && <small>{x.note}</small>}</> },
]

function Orders() {
  const { send } = useApp()
  const { data, error } = useData<Order[]>('sales/orders')
  const [creating, setCreating] = useState(false)
  const act = (order: Order, action: 'confirm' | 'cancel') => {
    if (action === 'cancel' && !window.confirm(`Batalkan ${order.number}?`)) return
    void send(`sales/orders/${order.id}/${action}`, {},
      action === 'confirm' ? 'Quotation menjadi Sales Order dan stok sudah dicek' : `${order.number} dibatalkan`)
  }
  return (
    <Panel title="Quotation dan Sales Order"
      hint="Konfirmasi quotation akan mengecek stok semua lokasi dan batas kredit customer."
      actions={<Act roles={['SALES']} onClick={() => setCreating(true)}><Plus size={16} />Pesanan baru</Act>}>
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada pesanan."
        search={(x) => `${x.number} ${x.customer} ${x.location} ${items(x)}`}
        columns={[...base,
          { head: 'Nilai', right: true, cell: (x) => rp(x.total) },
          { head: 'Status', cell: (x) => <Pill code={x.status} /> },
          { head: 'Tindakan', cell: (x) => (
            <div className="actions">
              {x.status === 'QUOTATION' && <Act roles={['SALES']} onClick={() => act(x, 'confirm')}>Jadikan SO</Act>}
              {['QUOTATION', 'SIAP_KIRIM', 'MENUNGGU_STOK'].includes(x.status) &&
                <Act roles={['SALES']} kind="danger" onClick={() => act(x, 'cancel')}>Batalkan</Act>}
            </div>
          ) }]} />
      {creating && <NewOrder onClose={() => setCreating(false)} />}
    </Panel>
  )
}

function NewOrder({ onClose }: { onClose: () => void }) {
  const { customers, locations, materials, send } = useApp()
  const products = materials.filter((x) => x.category === 'FG')
  const [lines, setLines] = useState([{ key: 0, material: products[0]?.id ?? 0, quantity: 1 }])
  const [busy, setBusy] = useState(false)
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const mode = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') ?? 'quotation'
    setBusy(true)
    const result = await send<Order>('sales/orders', {
      mode, customer_id: Number(form.get('customer')), location_id: Number(form.get('location')), note: form.get('note'),
      lines: lines.map((x) => ({ material_id: x.material, quantity: x.quantity })),
    }, mode === 'quotation' ? 'Quotation dibuat' : 'Sales Order dibuat dan stok sudah dicek')
    setBusy(false)
    if (result) onClose()
  }
  const change = (key: number, values: object) => setLines(lines.map((x) => (x.key === key ? { ...x, ...values } : x)))
  return (
    <Modal title="Pesanan baru" wide onClose={onClose}>
      <form onSubmit={(event) => void submit(event)}>
        <div className="fields two">
          <label className="field"><span>Customer</span><select name="customer">
            {customers.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
          <label className="field"><span>Lokasi penjualan</span><select name="location">
            {locations.filter((x) => !['GUDANG', 'PRODUKSI'].includes(x.location_type))
              .map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        </div>
        <div className="line-editor">
          {lines.map((line) => {
            const product = products.find((x) => x.id === line.material)
            return (
              <div key={line.key}>
                <select aria-label="Produk" value={line.material} onChange={(e) => change(line.key, { material: Number(e.target.value) })}>
                  {products.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.kadar})</option>)}</select>
                <input aria-label="Jumlah" type="number" min={1} step={1} required value={line.quantity}
                  onChange={(e) => change(line.key, { quantity: Number(e.target.value) })} />
                <small className={product && product.available < line.quantity ? 'bad-text' : ''}>
                  Stok bebas {num(product?.available ?? 0)}{product && product.available < line.quantity && ', sisanya diproduksi'}</small>
                <button type="button" className="icon-button" aria-label="Hapus baris" disabled={lines.length === 1}
                  onClick={() => setLines(lines.filter((x) => x.key !== line.key))}><Trash2 size={16} /></button>
              </div>
            )
          })}
          <button type="button" className="more" onClick={() =>
            setLines([...lines, { key: Math.max(...lines.map((x) => x.key)) + 1, material: products[0]?.id ?? 0, quantity: 1 }])}>
            Tambah produk</button>
        </div>
        <div className="fields"><label className="field"><span>Catatan <small>(opsional)</small></span><input name="note" /></label></div>
        <footer>
          <button type="submit" value="quotation" className="button secondary" disabled={busy}>Simpan quotation</button>
          <button type="submit" value="order" className="button primary" disabled={busy}>Langsung jadi SO</button>
        </footer>
      </form>
    </Modal>
  )
}

function Shipping() {
  const { send } = useApp()
  const { data, error } = useData<Order[]>('sales/orders')
  const { data: deliveries } = useData<Delivery[]>('sales/deliveries')
  const [picking, setPicking] = useState<Order | null>(null)
  return (
    <>
      <Panel title="Siap dikirim" hint="Gudang mengambil barang dengan scan. Setelah dikirim, stok berkurang dan HPP tercatat otomatis.">
        <Table rows={data?.filter((x) => x.status === 'SIAP_KIRIM').reverse() ?? null} error={error} id={(x) => x.id}
          empty="Tidak ada pesanan yang menunggu dikirim."
          columns={[...base, { head: 'Tindakan', cell: (x) =>
            <Act roles={['GUDANG']} onClick={() => setPicking(x)}>Ambil dan kirim</Act> }]} />
      </Panel>
      <Panel title="Riwayat pengiriman">
        <Table rows={deliveries} id={(x) => x.id} empty="Belum ada pengiriman."
          search={(x) => `${x.number} ${x.order} ${x.customer}`}
          columns={[
            { head: 'Surat jalan', cell: (x) => <DocLink code={x.number} /> },
            { head: 'Tanggal', cell: (x) => date(x.created_at) },
            { head: 'Pesanan', cell: (x) => <DocLink code={x.order} /> },
            { head: 'Customer', cell: (x) => <>{x.customer}<small>{x.location}</small></> },
            { head: 'Status', cell: (x) => <Pill code={x.status} /> }]} />
      </Panel>
      {picking && (
        <ScanPicker title={`Ambil barang ${picking.number}`} submit="Kirim barang" onClose={() => setPicking(null)}
          needs={picking.lines} onSubmit={async (allocations) =>
            Boolean(await send(`sales/orders/${picking.id}/deliver`, { allocations }, `${picking.number} dikirim`))} />
      )}
    </>
  )
}
