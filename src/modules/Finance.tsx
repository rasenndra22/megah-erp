import { useState } from 'react'
import type { AccountRow, Billing, Delivery, Journal, MetalPrice, PurchaseOrder, Statements, VendorInvoice } from '../api'
import { useApp, useData } from '../context'
import { date, dateTime, isoDay, num, rp } from '../format'
import { Act, DocLink, FormModal, Panel, Pill, Table } from '../ui'

export function Finance({ tab }: { tab: string }) {
  if (tab === 'payables') return <Payables />
  if (tab === 'prices') return <Prices />
  if (tab === 'journals') return <Journals />
  return tab === 'reports' ? <Reports /> : <Receivables />
}

const METHODS: [string, string][] = [['TRANSFER', 'Transfer'], ['TUNAI', 'Tunai'], ['KARTU', 'Kartu']]

function Aging({ rows }: { rows: { open: number; days: number }[] }) {
  const buckets: [string, (d: number) => boolean][] = [
    ['Belum jatuh tempo', (d) => d === 0], ['1–30 hari', (d) => d > 0 && d <= 30],
    ['31–60 hari', (d) => d > 30 && d <= 60], ['Lebih dari 60 hari', (d) => d > 60]]
  return (
    <dl className="stats compact">
      {buckets.map(([label, test], index) => {
        const total = rows.filter((x) => test(x.days)).reduce((t, x) => t + x.open, 0)
        return <div key={label}><dt>{label}</dt><dd className={index && total ? 'late' : ''}>{rp(total)}</dd></div>
      })}
    </dl>
  )
}

function Receivables() {
  const { send } = useApp()
  const { data: deliveries } = useData<Delivery[]>('sales/deliveries')
  const { data, error } = useData<Billing[]>('sales/billings')
  const [bill, setBill] = useState<Delivery | null>(null)
  const [pay, setPay] = useState<Billing | null>(null)
  const open = data?.filter((x) => x.status === 'TERBUKA') ?? []
  return (
    <>
      <Panel title="Pengiriman belum ditagih" hint="Invoice mencatat piutang, penjualan, dan PPN sekaligus.">
        <Table rows={deliveries?.filter((x) => x.status === 'DIKIRIM') ?? null} id={(x) => x.id} empty="Semua pengiriman sudah ditagih."
          columns={[
            { head: 'Surat jalan', cell: (x) => <><DocLink code={x.number} /><small>{date(x.created_at)}</small></> },
            { head: 'Pesanan', cell: (x) => <DocLink code={x.order} /> },
            { head: 'Customer', cell: (x) => x.customer }, { head: 'Nilai', right: true, cell: (x) => rp(x.total) },
            { head: 'Tindakan', cell: (x) => <Act roles={['FINANCE']} onClick={() => setBill(x)}>Buat invoice</Act> }]} />
      </Panel>
      <Panel title="Umur piutang"><Aging rows={open.map((x) => ({ open: x.open, days: x.days_overdue }))} /></Panel>
      <Panel title="Invoice customer">
        <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada invoice." search={(x) => `${x.number} ${x.order} ${x.customer} ${x.status}`}
          columns={[
            { head: 'Invoice', cell: (x) => <><DocLink code={x.number} /><small>{date(x.created_at)}</small></> },
            { head: 'Customer', cell: (x) => x.customer }, { head: 'Total', right: true, cell: (x) => rp(x.total) },
            { head: 'Sisa', right: true, cell: (x) => rp(x.open) },
            { head: 'Jatuh tempo', cell: (x) => <>{date(x.due_date)}{x.days_overdue > 0 && <small className="bad-text">Lewat {x.days_overdue} hari</small>}</> },
            { head: 'Status', cell: (x) => <Pill code={x.status} /> },
            { head: 'Tindakan', cell: (x) => (x.status === 'TERBUKA' ? <Act roles={['FINANCE']} onClick={() => setPay(x)}>Terima pembayaran</Act> : null) }]} />
      </Panel>
      {bill && (
        <FormModal title={`Invoice untuk ${bill.order}`} submit="Terbitkan invoice" onClose={() => setBill(null)}
          intro={`${bill.customer}, nilai barang ${rp(bill.total)}.`}
          fields={[{ name: 'tax_percent', label: 'PPN (%)', type: 'number', min: 0, max: 100, value: 1.1 }]}
          onSubmit={async (values) => Boolean(await send(`sales/deliveries/${bill.id}/bill`, values, 'Invoice terbit dan piutang tercatat'))} />
      )}
      {pay && (
        <FormModal title={`Pembayaran ${pay.number}`} submit="Simpan pembayaran" onClose={() => setPay(null)}
          intro={`${pay.customer}, sisa tagihan ${rp(pay.open)}. Boleh dibayar sebagian.`}
          fields={[{ name: 'amount', label: 'Jumlah (Rp)', type: 'number', min: 1, max: pay.open, value: pay.open },
            { name: 'method', label: 'Cara bayar', type: 'select', options: METHODS }]}
          onSubmit={async (values) => Boolean(await send(`sales/billings/${pay.id}/pay`, values, 'Pembayaran dicatat'))} />
      )}
    </>
  )
}

function Payables() {
  const { send } = useApp()
  const { data: orders } = useData<PurchaseOrder[]>('purchasing/orders')
  const { data, error } = useData<VendorInvoice[]>('purchasing/invoices')
  const [bill, setBill] = useState<PurchaseOrder | null>(null)
  const [pay, setPay] = useState<VendorInvoice | null>(null)
  const blocked = new Set(data?.filter((x) => x.status === 'DIBLOKIR').map((x) => x.po))
  const decide = (x: VendorInvoice, approve: boolean) =>
    void send(`purchasing/invoices/${x.id}/decide`, { approve }, approve ? 'Faktur disetujui dan menjadi hutang' : 'Faktur ditolak')
  return (
    <>
      <Panel title="Barang diterima, faktur belum dicatat" hint="Faktur dicocokkan dengan PO dan penerimaan. Bila jumlah atau harga berbeda, faktur diblokir.">
        <Table rows={orders?.filter((x) => x.received > x.invoiced && !blocked.has(x.number)) ?? null} id={(x) => x.id} empty="Semua penerimaan sudah difakturkan."
          columns={[
            { head: 'PO', cell: (x) => <DocLink code={x.number} /> },
            { head: 'Vendor', cell: (x) => <>{x.supplier}<small>{x.material}</small></> },
            { head: 'Belum difakturkan', right: true, cell: (x) => `${num(x.received - x.invoiced)} ${x.uom}` },
            { head: 'Harga PO', right: true, cell: (x) => rp(x.unit_price) },
            { head: 'Tindakan', cell: (x) => <Act roles={['FINANCE']} onClick={() => setBill(x)}>Catat faktur</Act> }]} />
      </Panel>
      <Panel title="Umur hutang"><Aging rows={(data ?? []).filter((x) => x.status === 'TERBUKA').map((x) => ({ open: x.open, days: x.days_overdue }))} /></Panel>
      <Panel title="Faktur vendor">
        <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada faktur." search={(x) => `${x.number} ${x.vendor_ref} ${x.supplier} ${x.po} ${x.status}`}
          columns={[
            { head: 'Faktur', cell: (x) => <><DocLink code={x.number} /><small>{x.vendor_ref}</small></> },
            { head: 'Vendor', cell: (x) => <>{x.supplier}<small>{x.po}</small></> },
            { head: 'Nilai', right: true, cell: (x) => <>{rp(x.amount)}<small>{num(x.quantity)} {x.uom} × {rp(x.unit_price)}</small></> },
            { head: 'Sisa', right: true, cell: (x) => (x.status === 'TERBUKA' ? rp(x.open) : '–') },
            { head: 'Jatuh tempo', cell: (x) => <>{date(x.due_date)}{x.days_overdue > 0 && <small className="bad-text">Lewat {x.days_overdue} hari</small>}</> },
            { head: 'Status', cell: (x) => <><Pill code={x.status} />{x.status === 'DIBLOKIR' && <small className="bad-text">{x.block_reason}</small>}</> },
            { head: 'Tindakan', cell: (x) => (
              <div className="actions">
                {x.status === 'DIBLOKIR' && <><Act roles={['MANAGER']} onClick={() => decide(x, true)}>Setujui selisih</Act>
                  <Act roles={['MANAGER']} kind="danger" onClick={() => decide(x, false)}>Tolak</Act></>}
                {x.status === 'TERBUKA' && <Act roles={['FINANCE']} onClick={() => setPay(x)}>Bayar</Act>}
              </div>) }]} />
      </Panel>
      {bill && (
        <FormModal title={`Faktur untuk ${bill.number}`} submit="Cocokkan dan simpan" onClose={() => setBill(null)}
          intro="Isi sesuai faktur dari vendor, bukan sesuai PO."
          fields={[
            { name: 'vendor_ref', label: 'Nomor faktur vendor' },
            { name: 'quantity', label: `Jumlah (${bill.uom})`, type: 'number', min: 0.001, value: bill.received - bill.invoiced },
            { name: 'unit_price', label: `Harga per ${bill.uom} (Rp)`, type: 'number', min: 0.01, value: bill.unit_price }]}
          onSubmit={async (values) => Boolean(await send(`purchasing/orders/${bill.id}/invoice`, values, 'Faktur dicatat, lihat hasil pencocokan di tabel'))} />
      )}
      {pay && (
        <FormModal title={`Bayar ${pay.vendor_ref}`} submit="Bayar vendor" onClose={() => setPay(null)}
          intro={`${pay.supplier}, sisa hutang ${rp(pay.open)}.`}
          fields={[{ name: 'amount', label: 'Jumlah (Rp)', type: 'number', min: 1, max: pay.open, value: pay.open }]}
          onSubmit={async (values) => Boolean(await send(`purchasing/invoices/${pay.id}/pay`, values, 'Pembayaran vendor dicatat'))} />
      )}
    </>
  )
}

function Prices() {
  const { send } = useApp()
  const { data, error } = useData<MetalPrice[]>('master/metal-prices')
  const [open, setOpen] = useState<MetalPrice | null>(null)
  return (
    <Panel title="Harga logam per gram" hint="Harga baru berlaku hari ini dan langsung dipakai kasir serta pesanan baru.">
      <Table rows={data} error={error} id={(x) => x.kadar} empty="Belum ada harga." columns={[
        { head: 'Kadar', cell: (x) => <b>{x.kadar === '925' ? 'Perak 925' : `Emas ${x.kadar}`}</b> },
        { head: 'Harga jual', right: true, cell: (x) => rp(x.price) },
        { head: 'Sebelumnya', right: true, cell: (x) => (x.previous ? rp(x.previous) : '–') },
        { head: 'Berlaku sejak', cell: (x) => date(x.valid_from) },
        { head: 'Tindakan', cell: (x) => <Act roles={['FINANCE']} onClick={() => setOpen(x)}>Ubah harga</Act> }]} />
      {open && (
        <FormModal title={`Harga ${open.kadar}`} submit="Simpan harga" onClose={() => setOpen(null)}
          fields={[{ name: 'price_per_gram', label: 'Harga per gram (Rp)', type: 'number', min: 1, value: open.price }]}
          onSubmit={async (values) => Boolean(await send('master/metal-prices', { kadar: open.kadar, ...values }, 'Harga hari ini diperbarui'))} />
      )}
    </Panel>
  )
}

function Journals() {
  const { data, error } = useData<Journal[]>('finance/journals')
  return (
    <Panel title="Jurnal otomatis" hint="150 jurnal terakhir. Setiap jurnal dibuat dari transaksi, tidak diketik manual.">
      <Table rows={data} error={error} id={(x) => x.id} empty="Belum ada jurnal." search={(x) => `${x.number} ${x.ref} ${x.description}`}
        columns={[
          { head: 'Jurnal', cell: (x) => <>{x.number}<small>{dateTime(x.posted_at)}</small></> },
          { head: 'Dokumen', cell: (x) => <><DocLink code={x.ref} /><small>{x.description}</small></> },
          { head: 'Akun', cell: (x) => x.items.map((i, n) => <div key={n} className={i.credit ? 'credit' : ''}>{i.account} {i.name}</div>) },
          { head: 'Debit', right: true, cell: (x) => x.items.map((i, n) => <div key={n}>{i.debit ? rp(i.debit) : '\u00a0'}</div>) },
          { head: 'Kredit', right: true, cell: (x) => x.items.map((i, n) => <div key={n}>{i.credit ? rp(i.credit) : '\u00a0'}</div>) }]} />
    </Panel>
  )
}

function Lines({ title, rows, total }: { title: string; rows: AccountRow[]; total: number }) {
  return (
    <>
      <h3 className="sub">{title}</h3>
      <ul className="plain-list">
        {rows.map((x) => <li key={x.name}><span>{x.name}</span><b>{rp(x.amount)}</b></li>)}
        <li className="sum"><span>Total {title.toLowerCase()}</span><b>{rp(total)}</b></li>
      </ul>
    </>
  )
}

function Reports() {
  const [start, setStart] = useState(`${isoDay().slice(0, 7)}-01`)
  const [end, setEnd] = useState(isoDay())
  const { data, error } = useData<Statements>(`finance/statements?start=${start}&end=${end}`)
  const sum = (rows: AccountRow[]) => rows.reduce((t, x) => t + x.amount, 0)
  return (
    <>
      <div className="filters loose">
        <label className="field"><span>Dari</span><input type="date" value={start} max={end} onChange={(e) => e.target.value && setStart(e.target.value)} /></label>
        <label className="field"><span>Sampai</span><input type="date" value={end} min={start} onChange={(e) => e.target.value && setEnd(e.target.value)} /></label>
      </div>
      {error && <p className="empty bad-text">{error}</p>}
      {data && (
        <div className="split even">
          <Panel title="Laba rugi" hint={`${date(start)} sampai ${date(end)}`}>
            <Lines title="Pendapatan" rows={data.revenue} total={sum(data.revenue)} />
            <Lines title="Beban" rows={data.expense} total={sum(data.expense)} />
            <p className="result"><span>{data.profit >= 0 ? 'Laba' : 'Rugi'}</span><b>{rp(Math.abs(data.profit))}</b></p>
            <p className="muted pad">HPP hanya berisi biaya material. Upah dan overhead belum dihitung.</p>
          </Panel>
          <Panel title="Neraca" hint={`Per ${date(end)}`}>
            <Lines title="Aset" rows={data.assets} total={data.total_assets} />
            <Lines title="Kewajiban" rows={data.liabilities} total={sum(data.liabilities)} />
            <Lines title="Modal" rows={data.equity} total={sum(data.equity)} />
            <p className="result"><span>{Math.abs(data.total_assets - data.total_liabilities_equity) < 1 ? 'Seimbang' : 'Tidak seimbang'}</span>
              <b>{rp(data.total_liabilities_equity)}</b></p>
          </Panel>
        </div>
      )}
    </>
  )
}
