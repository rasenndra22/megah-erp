import { Barcode, Plus, Upload } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { Movement, Stock, StockCount, Transfer } from '../api'
import { BarcodeLabel } from '../Barcode'
import { ScanPicker } from '../ScanPicker'
import { useApp, useData } from '../context'
import { date, dateTime, moveName, num, rp } from '../format'
import { Act, DocLink, FormModal, Modal, Panel, Pill, Table } from '../ui'

export function Inventory({ tab }: { tab: string }) {
  if (tab === 'transfers') return <Transfers />
  if (tab === 'counts') return <Counts />
  return tab === 'movements' ? <Movements /> : <StockList />
}

const GROUPS: [string, string][] = [['', 'Semua barang'], ['FG', 'Barang jadi'], ['RM', 'Bahan baku'], ['SC', 'Komponen']]

function StockList() {
  const { locations, send } = useApp()
  const { data, error } = useData<Stock[]>('inventory/stock')
  const [group, setGroup] = useState('')
  const [place, setPlace] = useState(0)
  const [label, setLabel] = useState<Stock | null>(null)
  const [issue, setIssue] = useState<Stock | null>(null)
  const [form, setForm] = useState<'new' | 'import' | null>(null)
  const rows = data?.filter((x) => (!group || x.category === group) && (!place || x.location_id === place)) ?? null
  return (
    <Panel title="Stok per lot" hint={rows ? `Nilai persediaan yang tampil ${rp(rows.reduce((t, x) => t + x.value, 0))}` : undefined}
      actions={<>
        <Act roles={['GUDANG', 'PURCHASING', 'RND']} kind="secondary" onClick={() => setForm('import')}><Upload size={16} />Upload CSV</Act>
        <Act roles={['GUDANG', 'PURCHASING', 'RND']} onClick={() => setForm('new')}><Plus size={16} />Material baru</Act></>}>
      <div className="filters">
        <select aria-label="Jenis barang" value={group} onChange={(e) => setGroup(e.target.value)}>
          {GROUPS.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select>
        <select aria-label="Lokasi" value={place} onChange={(e) => setPlace(Number(e.target.value))}>
          <option value={0}>Semua lokasi</option>
          {locations.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
      </div>
      <Table rows={rows} error={error} id={(x) => `${x.lot_id}-${x.location_id}`} empty="Tidak ada stok untuk pilihan ini."
        search={(x) => `${x.lot} ${x.code} ${x.material} ${x.location}`}
        columns={[
          { head: 'Barcode / lot', cell: (x) => <DocLink code={x.lot} /> },
          { head: 'Barang', cell: (x) => <>{x.material}<small>{x.code}{x.kadar && ` · ${x.kadar}`}</small></> },
          { head: 'Lokasi', cell: (x) => <>{x.location}<small>{x.category !== 'FG' ? 'Stok produksi' : 'Stok penjualan'}</small></> },
          { head: 'Jumlah', right: true, cell: (x) => <>{num(x.quantity)} {x.uom}{x.alt_quantity && <small>{num(x.alt_quantity)} {x.alt_uom}</small>}</> },
          { head: 'Berat per satuan', right: true, cell: (x) => `${num(x.weight)} gr` },
          { head: 'Nilai', right: true, cell: (x) => rp(x.value) },
          { head: 'Asal', cell: (x) => (x.source.includes('-') ? <DocLink code={x.source} /> : x.source) },
          { head: 'Tindakan', cell: (x) => (
            <div className="actions">
              <button type="button" className="button secondary" onClick={() => setLabel(x)}><Barcode size={16} />Label</button>
              <Act roles={['GUDANG']} kind="secondary" onClick={() => setIssue(x)}>Keluarkan</Act>
            </div>) }]} />
      {label && <BarcodeLabel stock={label} onClose={() => setLabel(null)} />}
      {issue && (
        <FormModal title={`Keluarkan ${issue.lot}`} submit="Keluarkan" onClose={() => setIssue(null)}
          intro="Untuk keperluan selain penjualan dan SPK, misalnya sampel atau barang rusak. Nilainya dicatat sebagai beban."
          fields={[
            { name: 'quantity', label: `Jumlah (${issue.uom})`, type: 'number', min: 0.001, max: issue.quantity },
            { name: 'reason', label: 'Alasan', type: 'textarea' }]}
          onSubmit={async (values) => Boolean(await send('inventory/issues',
            { ...values, lot_number: issue.lot, location_id: issue.location_id }, 'Pengeluaran barang dicatat'))} />
      )}
      {form === 'import' && (
        <FormModal title="Upload material" submit="Upload" onClose={() => setForm(null)}
          intro="Pakai kolom yang sama dengan dataset_erp.csv. Hanya baris dengan jenis MATERIAL yang dibaca; kode yang sudah ada akan diperbarui."
          fields={[{ name: 'csv', label: 'File CSV', type: 'file' }]}
          onSubmit={async (values) => Boolean(await send('master/materials/import', values, 'Data material diperbarui'))} />
      )}
      {form === 'new' && (
        <FormModal title="Material baru" submit="Simpan" onClose={() => setForm(null)} fields={[
          { name: 'category', label: 'Jenis', type: 'select', options: [['FG', 'Barang jadi'], ['SC', 'Komponen'], ['RM', 'Bahan baku']] },
          { name: 'code', label: 'Kode', hint: 'Contoh: FG-130' }, { name: 'name', label: 'Nama' },
          { name: 'family', label: 'Kelompok produk', type: 'select', hint: 'Menentukan tahap produksi barang jadi.',
            options: [['', 'Tidak ada'], ['CINCIN', 'Cincin'], ['KALUNG', 'Kalung'], ['GELANG', 'Gelang'], ['ANTING', 'Anting']] },
          { name: 'kadar', label: 'Kadar', type: 'select', options: [['', 'Tidak ada'], ['24K', '24K'], ['18K', '18K'], ['925', 'Perak 925']] },
          { name: 'base_uom', label: 'Satuan', value: 'pcs' },
          { name: 'standard_weight', label: 'Berat per satuan (gr)', type: 'number', min: 0, value: 0 },
          { name: 'standard_price', label: 'Harga beli, atau ongkos pembuatan untuk barang jadi (Rp)', type: 'number', min: 0, value: 0 },
          { name: 'lead_time_days', label: 'Lama pengadaan (hari)', type: 'number', min: 0, step: 1, value: 0 },
          { name: 'min_stock', label: 'Stok minimum', type: 'number', min: 0, value: 0 }]}
          onSubmit={async (values) => Boolean(await send('master/materials', values, 'Material disimpan'))} />
      )}
    </Panel>
  )
}

function Transfers() {
  const { materials, locations, send, notify } = useApp()
  const { data, error } = useData<Transfer[]>('inventory/transfers')
  const [adding, setAdding] = useState(false)
  const [sending, setSending] = useState<Transfer | null>(null)
  const [receiving, setReceiving] = useState<Transfer | null>(null)
  const { data: stocks } = useData<Stock[]>('inventory/stock')
  return (
    <Panel title="Transfer antarlokasi" hint="Cabang meminta, gudang mengirim dengan scan, penerima scan barcode yang sama."
      actions={<Act roles={['SALES', 'PPIC', 'GUDANG']} onClick={() => setAdding(true)}><Plus size={16} />Minta barang</Act>}>
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada transfer." search={(x) => `${x.number} ${x.material} ${x.to} ${x.lot}`}
        columns={[
          { head: 'Nomor', cell: (x) => <>{x.number}<small>{date(x.created_at)}</small></> },
          { head: 'Barang', cell: (x) => <>{x.material}<small>{num(x.quantity)} {x.uom}</small></> },
          { head: 'Rute', cell: (x) => `${x.from ?? 'Belum ditentukan'} → ${x.to}` },
          { head: 'Lot', cell: (x) => <DocLink code={x.lot} /> },
          { head: 'Status', cell: (x) => <Pill code={x.status} /> },
          { head: 'Tindakan', cell: (x) => (
            <div className="actions">
              {x.status === 'DIMINTA' && <>
                <Act roles={['GUDANG']} onClick={() => setSending(x)}>Scan dan kirim</Act>
                <Act roles={['SALES', 'PPIC', 'GUDANG']} kind="danger" onClick={() =>
                  void send(`inventory/transfers/${x.id}/cancel`, {}, `${x.number} dibatalkan`)}>Batalkan</Act></>}
              {x.status === 'DALAM_PERJALANAN' && <Act roles={['SALES', 'GUDANG', 'PRODUKSI']} onClick={() => setReceiving(x)}>Terima</Act>}
            </div>) }]} />
      {adding && (
        <FormModal title="Minta barang" submit="Kirim permintaan" onClose={() => setAdding(false)} fields={[
          { name: 'material_id', label: 'Barang', type: 'select', options: materials.map((x) => [x.id, `${x.name} (total stok ${num(x.on_hand)})`]) },
          { name: 'quantity', label: 'Jumlah', type: 'number', min: 0.001, value: 1 },
          { name: 'to_location_id', label: 'Kirim ke', type: 'select', options: locations.map((x) => [x.id, x.name]) }]}
          onSubmit={async (values) => Boolean(await send('inventory/transfers', values, 'Permintaan diteruskan ke gudang'))} />
      )}
      {sending && (
        <ScanPicker title={`Kirim ${sending.number} ke ${sending.to}`} submit="Kirim transfer" onClose={() => setSending(null)}
          needs={[sending]} onSubmit={async (rows) => {
            const lot = stocks?.find((x) => x.lot_id === rows[0].lot_id)?.lot
            if (rows.length > 1) { notify('Satu transfer berisi satu lot. Pilih lot yang jumlahnya cukup.', true); return false }
            const body = { lot_number: lot, from_location_id: rows[0].location_id }
            return Boolean(await send(`inventory/transfers/${sending.id}/send`, body, 'Barang dalam perjalanan'))
          }} />
      )}
      {receiving && (
        <FormModal title={`Terima ${receiving.number}`} submit="Terima barang" onClose={() => setReceiving(null)}
          intro={`Scan barcode pada barang. Barang yang dikirim: ${receiving.lot}.`}
          fields={[{ name: 'lot_number', label: 'Barcode' }]}
          onSubmit={async (values) => Boolean(await send(`inventory/transfers/${receiving.id}/receive`, values, 'Barang masuk stok'))} />
      )}
    </Panel>
  )
}

function Counts() {
  const { locations, send } = useApp()
  const { data, error } = useData<StockCount[]>('inventory/counts')
  const [starting, setStarting] = useState(false)
  const [open, setOpen] = useState<StockCount | null>(null)
  return (
    <Panel title="Stock opname" hint="Petugas menghitung tanpa melihat angka sistem. Selisih diposting setelah disetujui Manager."
      actions={<Act roles={['GUDANG']} onClick={() => setStarting(true)}><Plus size={16} />Mulai opname</Act>}>
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada opname." columns={[
        { head: 'Nomor', cell: (x) => <>{x.number}<small>{date(x.created_at)}</small></> },
        { head: 'Lokasi', cell: (x) => x.location }, { head: 'Lot', right: true, cell: (x) => num(x.lines.length) },
        { head: 'Lot berselisih', right: true, cell: (x) => (x.status === 'DIHITUNG' ? '–' : num(x.lines.filter((l) => l.counted !== l.system).length)) },
        { head: 'Status', cell: (x) => <Pill code={x.status} /> },
        { head: 'Tindakan', cell: (x) => (x.status === 'DIHITUNG'
          ? <Act roles={['GUDANG']} onClick={() => setOpen(x)}>Isi hasil hitung</Act>
          : <button type="button" className="button secondary" onClick={() => setOpen(x)}>
            {x.status === 'DIPOSTING' ? 'Lihat' : 'Periksa selisih'}</button>) }]} />
      {starting && (
        <FormModal title="Mulai opname" submit="Mulai" onClose={() => setStarting(false)}
          fields={[{ name: 'location_id', label: 'Lokasi', type: 'select', options: locations.map((x) => [x.id, x.name]) }]}
          onSubmit={async (values) => Boolean(await send('inventory/counts', values, 'Daftar hitung siap diisi'))} />
      )}
      {open && <CountModal count={open} onClose={() => setOpen(null)} />}
    </Panel>
  )
}

function CountModal({ count, onClose }: { count: StockCount; onClose: () => void }) {
  const { send } = useApp()
  const counting = count.status === 'DIHITUNG'
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const results = Object.fromEntries(new FormData(event.currentTarget))
    if (await send(`inventory/counts/${count.id}/submit`, { results }, 'Hasil hitung dikirim ke Manager')) onClose()
  }
  const decide = async (approve: boolean) => {
    if (await send(`inventory/counts/${count.id}/decide`, { approve },
      approve ? 'Selisih diposting ke stok dan jurnal' : 'Dikembalikan ke gudang untuk dihitung ulang')) onClose()
  }
  return (
    <Modal title={`${count.number} · ${count.location}`} wide onClose={onClose}>
      <form onSubmit={(event) => void submit(event)}>
        <div className="modal-body"><table>
          <thead><tr><th>Barcode / lot</th><th>Barang</th>{!counting && <th className="right">Sistem</th>}
            <th className="right">Hasil hitung</th>{!counting && <th className="right">Selisih</th>}</tr></thead>
          <tbody>{count.lines.map((x) => (
            <tr key={x.id}><td>{x.lot}</td><td>{x.material}</td>
              {counting ? <td className="right"><input name={String(x.id)} type="number" min={0} step="any" required aria-label={`Hasil hitung ${x.lot}`} /> {x.uom}</td>
                : <><td className="right">{num(x.system ?? 0)}</td><td className="right">{num(x.counted ?? 0)} {x.uom}</td>
                  <td className="right"><b className={x.counted === x.system ? '' : 'bad-text'}>{num((x.counted ?? 0) - (x.system ?? 0))}</b></td></>}
            </tr>))}</tbody>
        </table></div>
        <footer>
          {counting && <button type="submit" className="button primary">Kirim hasil hitung</button>}
          {count.status === 'MENUNGGU_PERSETUJUAN' && <>
            <Act roles={['MANAGER']} kind="secondary" onClick={() => void decide(false)}>Hitung ulang</Act>
            <Act roles={['MANAGER']} onClick={() => void decide(true)}>Setujui dan posting</Act></>}
        </footer>
      </form>
    </Modal>
  )
}

function Movements() {
  const { data, error } = useData<Movement[]>('inventory/movements')
  return (
    <Panel title="Riwayat pergerakan" hint="200 pergerakan stok terakhir">
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada pergerakan." page={20}
        search={(x) => `${x.reference} ${x.lot} ${x.material} ${moveName(x.type)}`}
        columns={[
          { head: 'Waktu', cell: (x) => dateTime(x.created_at) },
          { head: 'Jenis', cell: (x) => <>{moveName(x.type)}<small>{x.reference}</small></> },
          { head: 'Barang', cell: (x) => <>{x.material}<small><DocLink code={x.lot} /></small></> },
          { head: 'Jumlah', right: true, cell: (x) => `${num(x.quantity)} ${x.uom}` },
          { head: 'Dari', cell: (x) => x.from || '–' }, { head: 'Ke', cell: (x) => x.to || '–' },
          { head: 'Catatan', cell: (x) => x.note || '–' }]} />
    </Panel>
  )
}
