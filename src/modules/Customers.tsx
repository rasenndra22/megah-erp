import { Plus } from 'lucide-react'
import { useState } from 'react'
import type { Customer } from '../api'
import { can, useApp } from '../context'
import { num, rp } from '../format'
import { Act, FormModal, Panel, Table } from '../ui'

export function Customers() {
  const { customers, role, send } = useApp()
  const [editing, setEditing] = useState<Customer | 'new' | null>(null)
  const row = editing === 'new' ? null : editing
  const finance = can(role, ['FINANCE'])
  return (
    <Panel title="Customer" hint="Batas kredit dicek otomatis saat pesanan dikonfirmasi."
      actions={<Act roles={['SALES', 'FINANCE']} onClick={() => setEditing('new')}><Plus size={16} />Customer baru</Act>}>
      <Table rows={customers} id={(x) => x.id} empty="Belum ada customer." search={(x) => `${x.code} ${x.name}`}
        columns={[
          { head: 'Customer', cell: (x) => <>{x.name}<small>{x.code}</small></> },
          { head: 'Termin', cell: (x) => (x.payment_terms_days ? `${x.payment_terms_days} hari` : 'Tunai') },
          { head: 'Pesanan', right: true, cell: (x) => num(x.orders) },
          { head: 'Total penjualan', right: true, cell: (x) => rp(x.revenue) },
          { head: 'Piutang', right: true, cell: (x) => rp(x.receivable) },
          { head: 'Kredit terpakai', cell: (x) => (x.credit_limit ? (
            <div className="meter"><i className={x.exposure / x.credit_limit > 0.8 ? 'high' : ''}
              style={{ width: `${Math.min(100, (x.exposure / x.credit_limit) * 100)}%` }} />
              <small>{rp(x.exposure)} dari {rp(x.credit_limit)}</small></div>) : 'Tanpa batas') },
          { head: 'Tindakan', cell: (x) => <Act roles={['SALES', 'FINANCE']} kind="secondary" onClick={() => setEditing(x)}>Ubah</Act> }]} />
      {editing && (
        <FormModal title={row ? `Ubah ${row.name}` : 'Customer baru'} submit="Simpan" onClose={() => setEditing(null)}
          intro={!finance && row ? 'Termin dan batas kredit hanya dapat diubah Finance.' : undefined}
          fields={[
            { name: 'code', label: 'Kode', value: row?.code ?? `CUS-${String(customers.length + 1).padStart(3, '0')}` },
            { name: 'name', label: 'Nama', value: row?.name },
            { name: 'customer_type', label: 'Jenis', type: 'select', value: row?.customer_type,
              options: [['RETAIL', 'Retail'], ['TOKO', 'Toko'], ['KORPORAT', 'Korporat']] },
            ...(finance || !row ? [
              { name: 'payment_terms_days', label: 'Termin (hari)', type: 'number' as const, min: 0, step: 1, value: row?.payment_terms_days ?? 0 },
              { name: 'credit_limit', label: 'Batas kredit (Rp)', type: 'number' as const, min: 0, value: row?.credit_limit ?? 0, hint: 'Isi 0 untuk tanpa batas.' },
            ] : [])]}
          onSubmit={async (values) => Boolean(await send(row ? `master/customers/${row.id}` : 'master/customers',
            { payment_terms_days: row?.payment_terms_days, credit_limit: row?.credit_limit, ...values },
            'Data customer disimpan', row ? 'PUT' : 'POST'))} />
      )}
    </Panel>
  )
}
