import { Play, Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { Bom, Capacity, MrpResult, Spk } from '../api'
import { ScanPicker } from '../ScanPicker'
import { useApp, useData } from '../context'
import { date, isoDay, num, rp } from '../format'
import { Act, DocLink, FormModal, Modal, Panel, Pill, Table } from '../ui'

export function Production({ tab }: { tab: string }) {
  if (tab === 'mrp') return <Planning />
  return tab === 'bom' ? <Boms /> : <SpkList />
}

function SpkList() {
  const { materials, locations, send } = useApp()
  const { data, error } = useData<Spk[]>('production/spk')
  const [open, setOpen] = useState<{ spk: Spk | null; action: 'new' | 'issue' | 'finish' | 'receive' | 'schedule' } | null>(null)
  const close = () => setOpen(null)
  const spk = open?.spk
  const post = (row: Spk, action: string, text: string) => void send(`production/spk/${row.id}/${action}`, {}, text)
  const cancel = (row: Spk) => window.confirm(`Batalkan ${row.number}?`) && post(row, 'cancel', `${row.number} dibatalkan`)
  const next = (row: Spk) => {
    const last = row.ops_done + 1 >= row.operations.length
    switch (row.status) {
      case 'DIRENCANAKAN': return <>
        <Act roles={['PPIC']} onClick={() => post(row, 'release', `${row.number} dirilis ke gudang`)}>Rilis</Act>
        <Act roles={['PPIC']} kind="secondary" onClick={() => setOpen({ spk: row, action: 'schedule' })}>Jadwal</Act>
        <Act roles={['PPIC']} kind="danger" onClick={() => cancel(row)}>Batalkan</Act></>
      case 'DIRILIS': return <>
        <Act roles={['GUDANG']} onClick={() => setOpen({ spk: row, action: 'issue' })}>Keluarkan material</Act>
        <Act roles={['PPIC']} kind="danger" onClick={() => cancel(row)}>Batalkan</Act></>
      case 'DIKERJAKAN': return (
        <Act roles={['PRODUKSI']} onClick={() => last ? setOpen({ spk: row, action: 'finish' })
          : post(row, 'operation', `${row.operations[row.ops_done]} selesai`)}>
          Selesaikan {row.operations[row.ops_done]?.toLowerCase() ?? 'produksi'}</Act>)
      case 'MENUNGGU_TERIMA': return <Act roles={['GUDANG']} onClick={() => setOpen({ spk: row, action: 'receive' })}>Terima hasil</Act>
      default: return null
    }
  }
  return (
    <Panel title="Surat Perintah Kerja (SPK)"
      hint="Urutan: PPIC merilis, gudang mengeluarkan material, produksi mengonfirmasi tiap tahap, gudang menerima hasil."
      actions={<Act roles={['PPIC']} onClick={() => setOpen({ spk: null, action: 'new' })}><Plus size={16} />SPK baru</Act>}>
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada SPK." search={(x) => `${x.number} ${x.material} ${x.status}`}
        columns={[
          { head: 'SPK', cell: (x) => <><DocLink code={x.number} /><small>{x.note}</small></> },
          { head: 'Produk', cell: (x) => <>{x.material}<small>{num(x.quantity)} {x.uom}</small></> },
          { head: 'Jadwal', cell: (x) => <>{date(x.start_date)}<small className={x.late ? 'bad-text' : ''}>
            {x.late ? 'Terlambat, target' : 'Target'} {date(x.finish_date)}</small></> },
          { head: 'Tahap', cell: (x) => (
            <ol className="steps" aria-label={`${x.ops_done} dari ${x.operations.length} tahap selesai`}>
              {x.operations.map((name, i) => <li key={name} className={i < x.ops_done ? 'done' : ''} title={name}>{name.split(' ')[0]}</li>)}
            </ol>) },
          { head: 'Hasil', cell: (x) => (x.good_qty ? <>{num(x.good_qty)} baik, {num(x.scrap_qty)} gagal
            <small>{num(x.actual_weight)} gr/pcs, susut {num(x.loss_gram ?? 0)} gr</small></> : '–') },
          { head: 'Status', cell: (x) => <Pill code={x.status} /> },
          { head: 'Tindakan', cell: (x) => <div className="actions">{next(x)}</div> }]} />
      {open?.action === 'new' && (
        <FormModal title="SPK baru" submit="Buat SPK" onClose={close} fields={[
          { name: 'material_id', label: 'Produk', type: 'select', hint: 'Produk harus punya BOM final.',
            options: materials.filter((x) => x.category === 'FG').map((x) => [x.id, x.name]) },
          { name: 'quantity', label: 'Jumlah (pcs)', type: 'number', min: 1, step: 1, value: 5 },
          { name: 'start_date', label: 'Mulai', type: 'date', value: isoDay() }]}
          onSubmit={async (values) => Boolean(await send('production/spk', values, 'SPK direncanakan'))} />
      )}
      {spk && open.action === 'schedule' && (
        <FormModal title={`Jadwal ${spk.number}`} submit="Simpan jadwal" onClose={close}
          intro="Tanggal selesai dihitung dari waktu proses dan jam kerja work center."
          fields={[{ name: 'start_date', label: 'Mulai', type: 'date', value: spk.start_date }]}
          onSubmit={async (values) => Boolean(await send(`production/spk/${spk.id}/schedule`, values, 'Jadwal diperbarui'))} />
      )}
      {spk && open.action === 'issue' && (
        <ScanPicker title={`Material untuk ${spk.number}`} needs={spk.needs} submit="Keluarkan ke produksi" onClose={close}
          onSubmit={async (allocations) => Boolean(await send(`production/spk/${spk.id}/issue`, { allocations }, 'Material keluar dan masuk ke barang dalam proses'))} />
      )}
      {spk && open.action === 'finish' && (
        <FormModal title={`Hasil akhir ${spk.number}`} submit="Konfirmasi hasil" onClose={close}
          intro={<>Rencana {num(spk.quantity)} pcs, material terpakai {num(spk.material_weight)} gr. Berat yang diisi menjadi dasar harga jual.</>}
          fields={[
            { name: 'good_qty', label: 'Jumlah hasil baik (pcs)', type: 'number', min: 1, max: spk.quantity, step: 1, value: spk.quantity },
            { name: 'actual_weight', label: 'Berat aktual per pcs (gr)', type: 'number', min: 0.001,
              value: num(spk.standard_weight).replace(',', '.'), hint: `Berat standar ${num(spk.standard_weight)} gr.` }]}
          onSubmit={async (values) => Boolean(await send(`production/spk/${spk.id}/operation`, values, 'Hasil dikonfirmasi, menunggu diterima gudang'))} />
      )}
      {spk && open.action === 'receive' && (
        <FormModal title={`Terima hasil ${spk.number}`} submit="Terima barang" onClose={close}
          intro={<>{num(spk.good_qty)} pcs {spk.material} senilai {rp(spk.material_cost)}. Barcode lot memakai nomor SPK.</>}
          fields={[{ name: 'location_id', label: 'Simpan di', type: 'select',
            options: locations.filter((x) => x.location_type !== 'PRODUKSI').map((x) => [x.id, x.name]) }]}
          onSubmit={async (values) => Boolean(await send(`production/spk/${spk.id}/receive`, values, 'Barang jadi masuk stok, pesanan yang menunggu dicek ulang'))} />
      )}
    </Panel>
  )
}

function Planning() {
  const { materials, send } = useApp()
  const { data: capacity } = useData<Capacity>('production/capacity')
  const { data: forecasts } = useData<{ id: number; material: string; quantity: number; created_at: string }[]>('production/forecasts')
  const [result, setResult] = useState<MrpResult | null>(null)
  const [adding, setAdding] = useState(false)
  const run = async () => {
    const data = await send<MrpResult>('production/mrp', {}, 'MRP selesai dihitung')
    if (data) setResult(data)
  }
  return (
    <>
      <Panel title="Perencanaan kebutuhan (MRP)"
        hint="Menghitung pesanan yang menunggu stok, forecast, dan stok minimum. Kekurangan barang jadi menjadi SPK, kekurangan bahan menjadi PR."
        actions={<Act roles={['PPIC']} onClick={() => void run()}><Play size={16} />Jalankan MRP</Act>}>
        <Table rows={result?.rows ?? []} id={(x) => x.material_id} empty="Tekan Jalankan MRP untuk melihat kebutuhan bersih."
          columns={[
            { head: 'Barang', cell: (x) => <>{x.name}<small>{x.code}</small></> },
            { head: 'Kebutuhan', right: true, cell: (x) => `${num(x.gross)} ${x.uom}` },
            { head: 'Stok minimum', right: true, cell: (x) => num(x.min_stock) },
            { head: 'Stok bebas', right: true, cell: (x) => num(x.stock) },
            { head: 'Akan datang', right: true, cell: (x) => num(x.supply) },
            { head: 'Kurang', right: true, cell: (x) => <b className={x.net ? 'bad-text' : ''}>{num(x.net)}</b> },
            { head: 'Hasil', cell: (x) => <>{x.document && <DocLink code={x.document} />}<small>{x.message}</small></> }]} />
      </Panel>
      <div className="split">
        <Panel title="Beban work center" hint="Persentase jam terpakai dari kapasitas enam hari kerja per minggu">
          {!capacity ? <p className="empty">Memuat data…</p> : (
            <div className="table-wrap"><table>
              <thead><tr><th>Work center</th>{capacity.weeks.map((x) => <th key={x} className="right">Mulai {date(x).replace(/ \d{4}$/, '')}</th>)}</tr></thead>
              <tbody>{capacity.centers.map((x) => (
                <tr key={x.code}><td>{x.name}<small>{num(x.capacity_hours)} jam per minggu</small></td>
                  {x.weeks.map((w, i) => <td key={capacity.weeks[i]} className="right">
                    <b className={w.percent > 100 ? 'bad-text' : ''}>{w.percent}%</b><small>{num(w.hours)} jam</small></td>)}</tr>
              ))}</tbody>
            </table></div>
          )}
          {capacity?.centers.some((x) => x.weeks.some((w) => w.percent > 100)) &&
            <p className="pad bad-text">Ada minggu yang melebihi kapasitas. Mundurkan jadwal planned order di tab SPK.</p>}
        </Panel>
        <Panel title="Forecast penjualan" actions={<Act roles={['PPIC', 'SALES']} kind="secondary" onClick={() => setAdding(true)}><Plus size={16} />Tambah</Act>}>
          <Table rows={forecasts} id={(x) => x.id} empty="Belum ada forecast." columns={[
            { head: 'Produk', cell: (x) => x.material },
            { head: 'Jumlah', right: true, cell: (x) => `${num(x.quantity)} pcs` },
            { head: 'Tindakan', cell: (x) => <Act roles={['PPIC', 'SALES']} kind="secondary"
              onClick={() => void send(`production/forecasts/${x.id}/close`, {}, 'Forecast ditutup')}>Tutup</Act> }]} />
        </Panel>
      </div>
      {adding && (
        <FormModal title="Forecast baru" submit="Simpan" onClose={() => setAdding(false)} fields={[
          { name: 'material_id', label: 'Produk', type: 'select', options: materials.filter((x) => x.category === 'FG').map((x) => [x.id, x.name]) },
          { name: 'quantity', label: 'Perkiraan jumlah (pcs)', type: 'number', min: 1, step: 1, value: 10 }]}
          onSubmit={async (values) => Boolean(await send('production/forecasts', values, 'Forecast disimpan'))} />
      )}
    </>
  )
}

function Boms() {
  const { send } = useApp()
  const { data, error } = useData<Bom[]>('production/boms')
  const [open, setOpen] = useState<{ bom: Bom; action: 'edit' | 'final' } | null>(null)
  return (
    <Panel title="Bill of Materials" hint="R&D menyusun komponen produk. BOM harus disahkan sebelum produk dapat dibuatkan SPK.">
      <Table rows={data} error={error} id={(x) => x.material_id} empty="Belum ada produk." columns={[
        { head: 'Produk', cell: (x) => <>{x.name}<small>{x.code} · {x.family}</small></> },
        { head: 'Komponen', cell: (x) => x.lines.map((l) => `${l.component} ${num(l.quantity)} ${l.uom}`).join(', ') || '–' },
        { head: 'Berat teoritis', right: true, cell: (x) => (x.lines.length ? `${num(x.weight)} gr` : '–') },
        { head: 'Proses', cell: (x) => <>{x.routing.map((r) => r.name).join(' → ')}
          <small>{num(x.routing.reduce((t, r) => t + r.minutes, 0))} menit per pcs</small></> },
        { head: 'Status', cell: (x) => <Pill code={x.status} /> },
        { head: 'Tindakan', cell: (x) => (
          <div className="actions">
            {x.status === 'SEMENTARA' && <Act roles={['RND']} onClick={() => setOpen({ bom: x, action: 'final' })}>Sahkan</Act>}
            <Act roles={['RND']} kind={x.id ? 'secondary' : 'primary'} onClick={() => setOpen({ bom: x, action: 'edit' })}>
              {x.id ? 'Ubah' : 'Buat BOM'}</Act>
          </div>) }]} />
      {open?.action === 'edit' && <BomEditor bom={open.bom} all={data ?? []} onClose={() => setOpen(null)} />}
      {open?.action === 'final' && (
        <FormModal title={`Sahkan BOM ${open.bom.name}`} submit="Sahkan" onClose={() => setOpen(null)}
          intro={`Berat teoritis ${num(open.bom.weight)} gr. Isi berat sampel bila hasil timbang berbeda.`}
          fields={[{ name: 'sample_weight', label: 'Berat sampel (gr)', type: 'number', min: 0.001, optional: true }]}
          onSubmit={async (values) => Boolean(await send(`production/boms/${open.bom.id}/finalize`,
            { sample_weight: values.sample_weight || null }, 'BOM final, produk siap diproduksi'))} />
      )}
    </Panel>
  )
}

function BomEditor({ bom, all, onClose }: { bom: Bom; all: Bom[]; onClose: () => void }) {
  const { materials, send } = useApp()
  const components = materials.filter((x) => x.category !== 'FG')
  const template = all.find((x) => x.family === bom.family && x.id && x.material_id !== bom.material_id)
  const rows = (source?: Bom) => (source?.lines ?? []).map((x, key) => ({ key, component: x.component_id, quantity: String(x.quantity) }))
  const [lines, setLines] = useState(bom.lines.length ? rows(bom) : [{ key: 0, component: components[0]?.id ?? 0, quantity: '1' }])
  const weight = lines.reduce((total, x) =>
    total + Number(x.quantity) * (components.find((c) => c.id === x.component)?.standard_weight ?? 0), 0)
  const change = (key: number, values: object) => setLines(lines.map((x) => (x.key === key ? { ...x, ...values } : x)))
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (await send('production/boms', { material_id: bom.material_id,
      lines: lines.map((x) => ({ component_id: x.component, quantity: x.quantity })) }, 'BOM sementara disimpan')) onClose()
  }
  return (
    <Modal title={`BOM ${bom.name}`} wide onClose={onClose}>
      <form onSubmit={(event) => void submit(event)}>
        <div className="intro">Menyimpan perubahan mengembalikan BOM ke status sementara sampai disahkan lagi.
          {template && <> <button type="button" className="doc-link" onClick={() => setLines(rows(template))}>Pakai template {template.name}</button></>}</div>
        <div className="line-editor">
          {lines.map((line) => {
            const component = components.find((x) => x.id === line.component)
            return (
              <div key={line.key}>
                <select aria-label="Komponen" value={line.component} onChange={(e) => change(line.key, { component: Number(e.target.value) })}>
                  {components.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
                <input aria-label="Jumlah" type="number" min="0.001" step="any" required value={line.quantity}
                  onChange={(e) => change(line.key, { quantity: e.target.value })} />
                <small>{component?.base_uom} per pcs</small>
                <button type="button" className="icon-button" aria-label="Hapus komponen" disabled={lines.length === 1}
                  onClick={() => setLines(lines.filter((x) => x.key !== line.key))}><Trash2 size={16} /></button>
              </div>
            )
          })}
          <button type="button" className="more" onClick={() =>
            setLines([...lines, { key: Math.max(...lines.map((x) => x.key)) + 1, component: components[0]?.id ?? 0, quantity: '1' }])}>
            Tambah komponen</button>
        </div>
        <footer><span className="muted">Berat teoritis {num(weight)} gr</span>
          <button type="submit" className="button primary">Simpan BOM</button></footer>
      </form>
    </Modal>
  )
}
