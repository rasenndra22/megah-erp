import { ArrowRight } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ROLE_NAMES, type Dashboard as Data, type Task } from '../api'
import { useApp, useData } from '../context'
import { compactRp, dateTime, num, rp } from '../format'
import { Mascot } from '../Mascot'
import { DocLink, Panel } from '../ui'

const monthName = (key: string) =>
  new Date(`${key}-01T00:00:00`).toLocaleDateString('id-ID', { month: 'short', year: '2-digit' })

const greeting = () => {
  const hour = new Date().getHours()
  return hour < 11 ? 'Selamat pagi' : hour < 15 ? 'Selamat siang' : hour < 18 ? 'Selamat sore' : 'Selamat malam'
}

export function Dashboard() {
  const { role, go, send } = useApp()
  const { data, error } = useData<Data>('dashboard')
  const { data: tasks } = useData<Task[]>('tasks')
  if (error) return <p className="empty bad-text">{error}</p>
  if (!data) return <p className="empty">Memuat data…</p>
  const mine = tasks?.filter((task) => role === 'ADMIN' || task.role === role) ?? []
  const waiting = mine.reduce((total, task) => total + task.count, 0)
  const change = data.previous_revenue ? Math.round((data.revenue / data.previous_revenue - 1) * 100) : null
  const best = Math.max(1, ...data.by_location.map((x) => x.revenue))
  const reset = () => {
    if (window.confirm('Semua transaksi yang dibuat di aplikasi akan dihapus dan diganti isi dataset_erp.csv. Lanjutkan?')) {
      void send('master/reset', {}, 'Data demo dimuat ulang dari dataset_erp.csv')
    }
  }
  return (
    <>
      <div className="greet">
        <Mascot ring={false} mood={tasks && !waiting ? 'happy' : 'idle'} />
        <div><h2>{greeting()}, {ROLE_NAMES[role]}!</h2>
          {tasks && <p>{waiting ? `Ada ${waiting} pekerjaan yang menunggu.` : 'Semua pekerjaan sudah beres.'}</p>}</div>
      </div>
      <Panel title={role === 'ADMIN' ? 'Pekerjaan semua bagian' : `Tugas ${ROLE_NAMES[role]}`}
        hint="Klik salah satu untuk langsung mengerjakannya."
        actions={role === 'ADMIN' && <button type="button" className="button secondary" onClick={reset}>Muat ulang data demo</button>}>
        {mine.length === 0 ? <p className="empty">Tidak ada pekerjaan yang menunggu.</p> : (
          <div className="tasks">
            {mine.map((task) => (
              <button key={`${task.role}-${task.label}`} type="button" onClick={() => go(task.module, task.tab)}>
                <b>{task.count}</b>
                <span>{task.label}{role === 'ADMIN' && <small>{task.role_name}</small>}</span>
                <ArrowRight size={16} aria-hidden />
              </button>
            ))}
          </div>
        )}
      </Panel>
      <dl className="stats">
        <div><dt>Penjualan bulan ini</dt><dd>{compactRp(data.revenue)}</dd>
          <p>{change === null ? 'Belum ada pembanding' : `${change >= 0 ? 'Naik' : 'Turun'} ${Math.abs(change)}% dari bulan lalu`}</p></div>
        <div><dt>Pesanan berjalan</dt><dd>{data.open_orders}</dd>
          <p>{data.waiting_stock} menunggu stok, nilai {compactRp(data.open_orders_value)}</p></div>
        <div><dt>SPK aktif</dt><dd>{data.active_spk}</dd><p>{data.late_spk} lewat target selesai</p></div>
        <div><dt>Piutang</dt><dd>{compactRp(data.receivable)}</dd>
          <p className={data.overdue ? 'bad-text' : ''}>{compactRp(data.overdue)} jatuh tempo</p></div>
      </dl>
      <div className="split">
        <Panel title="Penjualan per bulan" hint="Dalam juta rupiah, sebelum PPN">
          <div className="chart">
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.monthly} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#e4e8e4" />
                <XAxis dataKey="month" tickFormatter={monthName} tickLine={false} axisLine={false} fontSize={13} />
                <YAxis tickLine={false} axisLine={false} fontSize={13} width={52} tickFormatter={(v: number) => num(v)} />
                <Tooltip cursor={{ fill: '#eef3f0' }} labelFormatter={(label) => monthName(String(label))}
                  formatter={(value) => [rp(Number(value) * 1e6), 'Penjualan']} />
                <Bar dataKey="revenue" fill="#176f5d" radius={[4, 4, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Lokasi penjualan bulan ini">
          <ul className="bars">
            {data.by_location.map((x) => (
              <li key={x.name}><span>{x.name}</span><b>{compactRp(x.revenue)}</b>
                <i style={{ width: `${(x.revenue / best) * 100}%` }} /></li>
            ))}
            {data.by_location.length === 0 && <li>Belum ada penjualan bulan ini.</li>}
          </ul>
          <h3 className="sub">Stok di bawah minimum</h3>
          <ul className="plain-list">
            {data.low_stock.map((x) => (
              <li key={x.name}><span>{x.name}</span><b className="bad-text">{num(x.stock)} dari {num(x.min_stock)} {x.uom}</b></li>
            ))}
            {data.low_stock.length === 0 && <li>Semua stok aman.</li>}
          </ul>
        </Panel>
      </div>
      <Panel title="Aktivitas terakhir">
        <ul className="feed">
          {data.activities.map((x) => (
            <li key={x.id}><time>{dateTime(x.created_at)}</time><span>{x.text}</span>
              <small>{x.role}</small>{x.reference.includes('-') && <DocLink code={x.reference} />}</li>
          ))}
        </ul>
      </Panel>
    </>
  )
}
