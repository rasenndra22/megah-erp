import { Plus } from 'lucide-react'
import { useState } from 'react'
import type { PurchaseOrder, Requisition, Stock } from '../api'
import { useApp, useData } from '../context'
import { date, isoDay, num, rp } from '../format'
import { Act, DocLink, FormModal, Panel, Pill, Table } from '../ui'

export function Procurement({ tab }: { tab: string }) {
  if (tab === 'vendors') return <Vendors />
  return tab === 'po' ? <Orders /> : <Requisitions />
}

function Requisitions() {
  const { materials, suppliers, send } = useApp()
  const { data, error } = useData<Requisition[]>('purchasing/requisitions')
  const [open, setOpen] = useState<{ pr: Requisition | null; action: 'new' | 'reject' | 'po' } | null>(null)
  const pr = open?.pr
  const close = () => setOpen(null)
  return (
    <Panel title="Purchase Requisition" hint="Permintaan beli dari MRP atau manual. Manager menyetujui, lalu Purchasing membuat PO."
      actions={<Act roles={['PPIC', 'GUDANG']} onClick={() => setOpen({ pr: null, action: 'new' })}><Plus size={16} />Ajukan PR</Act>}>
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada PR." search={(x) => `${x.number} ${x.material} ${x.status}`}
        columns={[
          { head: 'PR', cell: (x) => <><DocLink code={x.number} /><small>{date(x.created_at)}</small></> },
          { head: 'Material', cell: (x) => <>{x.material}<small>{x.note}</small></> },
          { head: 'Jumlah', right: true, cell: (x) => `${num(x.quantity)} ${x.uom}` },
          { head: 'Perkiraan nilai', right: true, cell: (x) => rp(x.quantity * x.standard_price) },
          { head: 'Sumber', cell: (x) => (x.source === 'MRP' ? 'MRP' : 'Manual') },
          { head: 'Status', cell: (x) => <Pill code={x.status} /> },
          { head: 'Tindakan', cell: (x) => (
            <div className="actions">
              {x.status === 'DIAJUKAN' && <>
                <Act roles={['MANAGER']} onClick={() => void send(`purchasing/requisitions/${x.id}/decide`, { approve: true }, `${x.number} disetujui`)}>Setujui</Act>
                <Act roles={['MANAGER']} kind="danger" onClick={() => setOpen({ pr: x, action: 'reject' })}>Tolak</Act></>}
              {x.status === 'DISETUJUI' && <Act roles={['PURCHASING']} onClick={() => setOpen({ pr: x, action: 'po' })}>Buat PO</Act>}
            </div>) }]} />
      {open?.action === 'new' && (
        <FormModal title="Ajukan PR" submit="Ajukan" onClose={close} fields={[
          { name: 'material_id', label: 'Material', type: 'select', options: materials.filter((x) => x.category !== 'FG')
            .map((x) => [x.id, `${x.name} (stok ${num(x.on_hand)} ${x.base_uom})`]) },
          { name: 'quantity', label: 'Jumlah', type: 'number', min: 0.001, hint: 'Dalam satuan dasar material.' },
          { name: 'note', label: 'Keperluan', optional: true }]}
          onSubmit={async (values) => Boolean(await send('purchasing/requisitions', values, 'PR diajukan ke Manager'))} />
      )}
      {pr && open.action === 'reject' && (
        <FormModal title={`Tolak ${pr.number}`} submit="Tolak PR" onClose={close} fields={[{ name: 'reason', label: 'Alasan', type: 'textarea' }]}
          onSubmit={async (values) => Boolean(await send(`purchasing/requisitions/${pr.id}/decide`, { approve: false, ...values }, `${pr.number} ditolak`))} />
      )}
      {pr && open.action === 'po' && (
        <FormModal title={`PO dari ${pr.number}`} submit="Buat PO" onClose={close}
          intro={`${pr.material}, ${num(pr.quantity)} ${pr.uom}. PO di atas Rp 100 juta menunggu rilis Manager.`}
          fields={[
            { name: 'supplier_id', label: 'Vendor', type: 'select', options: suppliers.map((x) => [x.id, `${x.name} (${x.category})`]) },
            { name: 'unit_price', label: `Harga per ${pr.uom} (Rp)`, type: 'number', min: 0.01, value: pr.standard_price },
            { name: 'due_date', label: 'Tenggat kirim', type: 'date', value: isoDay(pr.lead_time_days) }]}
          onSubmit={async (values) => Boolean(await send('purchasing/orders', { requisition_id: pr.id, ...values }, 'PO dibuat'))} />
      )}
    </Panel>
  )
}

function Orders() {
  const { locations, send } = useApp()
  const { data, error } = useData<PurchaseOrder[]>('purchasing/orders')
  const { data: stocks } = useData<Stock[]>('inventory/stock')
  const [open, setOpen] = useState<{ po: PurchaseOrder; action: 'receive' | 'return' } | null>(null)
  const po = open?.po
  const lots = (row: PurchaseOrder) => (stocks ?? []).filter((x) => x.source === row.number)
  return (
    <Panel title="Purchase Order" hint="Gudang mencatat barang datang. Nomor lot dan barcode dibuat otomatis.">
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada PO." search={(x) => `${x.number} ${x.supplier} ${x.material} ${x.status}`}
        columns={[
          { head: 'PO', cell: (x) => <><DocLink code={x.number} /><small>dari {x.requisition}</small></> },
          { head: 'Vendor', cell: (x) => <>{x.supplier}<small>{x.material}</small></> },
          { head: 'Diterima', right: true, cell: (x) => `${num(x.received)} / ${num(x.quantity)} ${x.uom}` },
          { head: 'Nilai', right: true, cell: (x) => <>{rp(x.total)}<small>{rp(x.unit_price)} per {x.uom}</small></> },
          { head: 'Tenggat', cell: (x) => <>{date(x.due_date)}{x.days_late > 0 && <small className="bad-text">Terlambat {x.days_late} hari</small>}</> },
          { head: 'Status', cell: (x) => <Pill code={x.status} /> },
          { head: 'Tindakan', cell: (x) => (
            <div className="actions">
              {x.status === 'MENUNGGU_RILIS' && <Act roles={['MANAGER']} onClick={() => void send(`purchasing/orders/${x.id}/release`, {}, `${x.number} dirilis`)}>Rilis PO</Act>}
              {x.status === 'DIRILIS' && <Act roles={['GUDANG']} onClick={() => setOpen({ po: x, action: 'receive' })}>Terima barang</Act>}
              {x.received > x.invoiced && lots(x).length > 0 && <Act roles={['GUDANG']} kind="secondary" onClick={() => setOpen({ po: x, action: 'return' })}>Retur</Act>}
            </div>) }]} />
      {po && open.action === 'receive' && (
        <FormModal title={`Terima barang ${po.number}`} submit="Simpan penerimaan" onClose={() => setOpen(null)}
          intro={`${po.material} dari ${po.supplier}. Boleh diterima sebagian.`}
          fields={[
            { name: 'quantity', label: `Jumlah (${po.uom})`, type: 'number', min: 0.001, max: po.quantity - po.received, value: po.quantity - po.received },
            ...(po.alt_uom ? [{ name: 'alt_quantity', label: `Jumlah (${po.alt_uom})`, type: 'number' as const, min: 0.001, value: 1 }] : []),
            { name: 'location_id', label: 'Simpan di', type: 'select', options: locations.map((x) => [x.id, x.name]) }]}
          onSubmit={async (values) => Boolean(await send(`purchasing/orders/${po.id}/receive`, values, 'Barang diterima, lot baru dibuat. Cetak labelnya di Inventory'))} />
      )}
      {po && open.action === 'return' && (
        <FormModal title={`Retur ${po.number}`} submit="Kirim retur" onClose={() => setOpen(null)}
          intro="PO dibuka lagi untuk menunggu barang pengganti."
          fields={[
            { name: 'source', label: 'Lot', type: 'select', options: lots(po).map((x) => [`${x.lot}|${x.location_id}`, `${x.lot}, ${x.location} (${num(x.quantity)})`]) },
            { name: 'quantity', label: `Jumlah (${po.uom})`, type: 'number', min: 0.001, max: po.received - po.invoiced },
            { name: 'reason', label: 'Alasan', type: 'textarea' }]}
          onSubmit={async ({ source, ...values }) => {
            const [lot_number, location_id] = source.split('|')
            return Boolean(await send(`purchasing/orders/${po.id}/return`, { ...values, lot_number, location_id }, 'Retur dicatat'))
          }} />
      )}
    </Panel>
  )
}

function Vendors() {
  const { suppliers, send } = useApp()
  const [adding, setAdding] = useState(false)
  return (
    <Panel title="Vendor" actions={<Act roles={['PURCHASING']} onClick={() => setAdding(true)}><Plus size={16} />Vendor baru</Act>}>
      <Table rows={suppliers} id={(x) => x.id} empty="Belum ada vendor." columns={[
        { head: 'Vendor', cell: (x) => <>{x.name}<small>{x.code}</small></> },
        { head: 'Kategori', cell: (x) => x.category }, { head: 'Termin', cell: (x) => `${x.payment_terms_days} hari` }]} />
      {adding && (
        <FormModal title="Vendor baru" submit="Simpan" onClose={() => setAdding(false)} fields={[
          { name: 'code', label: 'Kode', value: `SUP-${String(suppliers.length + 1).padStart(3, '0')}` },
          { name: 'name', label: 'Nama' }, { name: 'category', label: 'Kategori', optional: true },
          { name: 'payment_terms_days', label: 'Termin (hari)', type: 'number', min: 0, step: 1, value: 30 }]}
          onSubmit={async (values) => Boolean(await send('master/suppliers', values, 'Vendor disimpan'))} />
      )}
    </Panel>
  )
}
