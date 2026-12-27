import { Banknote, Boxes, Factory, Gem, KeyRound, LayoutDashboard, LogOut, Search, ShoppingBag, ShoppingCart, Users, type LucideIcon } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { request, ROLE_NAMES, SESSION_ENDED, type Account, type Customer, type Location, type Material, type Role, type Supplier, type Task, type Trace } from './api'
import { Context, type AppContext } from './context'
import { dateTime, longDate, moveName, rp } from './format'
import { Login } from './Login'
import { Mascot } from './Mascot'
import { Customers } from './modules/Customers'
import { Dashboard } from './modules/Dashboard'
import { Finance } from './modules/Finance'
import { Inventory } from './modules/Inventory'
import { Procurement } from './modules/Procurement'
import { Production } from './modules/Production'
import { Sales } from './modules/Sales'
import { FormModal, Modal, Tabs } from './ui'
import './App.css'

interface Module { name: string; icon: LucideIcon; tabs: [string, string][]; view: (tab: string) => ReactNode }

const MODULES: Module[] = [
  { name: 'Dashboard', icon: LayoutDashboard, tabs: [], view: () => <Dashboard /> },
  { name: 'Sales', icon: ShoppingBag, view: (tab) => <Sales tab={tab} />,
    tabs: [['cashier', 'Kasir'], ['orders', 'Quotation & SO'], ['shipping', 'Pengiriman']] },
  { name: 'Production', icon: Factory, view: (tab) => <Production tab={tab} />,
    tabs: [['spk', 'SPK'], ['mrp', 'MRP & kapasitas'], ['bom', 'BOM']] },
  { name: 'Procurement', icon: ShoppingCart, view: (tab) => <Procurement tab={tab} />,
    tabs: [['pr', 'Permintaan beli'], ['po', 'Purchase Order'], ['vendors', 'Vendor']] },
  { name: 'Inventory', icon: Boxes, view: (tab) => <Inventory tab={tab} />,
    tabs: [['stock', 'Stok'], ['transfers', 'Transfer'], ['counts', 'Stock opname'], ['movements', 'Riwayat']] },
  { name: 'Finance', icon: Banknote, view: (tab) => <Finance tab={tab} />,
    tabs: [['receivables', 'Piutang'], ['payables', 'Hutang'], ['prices', 'Harga logam'], ['journals', 'Jurnal'], ['reports', 'Laporan']] },
  { name: 'Customers', icon: Users, tabs: [], view: () => <Customers /> },
]

const readHash = () => {
  const [name, tab] = window.location.hash.slice(1).split('/')
  const module = MODULES.find((x) => x.name.toLowerCase() === name) ?? MODULES[0]
  return { module, tab: module.tabs.some(([key]) => key === tab) ? tab : module.tabs[0]?.[0] ?? '' }
}
const go = (module: string, tab = '') => { window.location.hash = tab ? `${module.toLowerCase()}/${tab}` : module.toLowerCase() }
const savedRole = () => {
  const value = localStorage.getItem('peran')
  return value && value in ROLE_NAMES ? (value as Role) : 'ADMIN'
}
const EMPTY = { materials: [] as Material[], locations: [] as Location[], customers: [] as Customer[], suppliers: [] as Supplier[], tasks: [] as Task[] }

/** Tampilkan halaman login sampai ada akun yang masuk. */
export default function App() {
  const [account, setAccount] = useState<Account | null>()
  const [notice, setNotice] = useState('')
  useEffect(() => {
    request<Account | null>('auth/me', 'ADMIN').then(setAccount)
      .catch((error: Error) => { setNotice(error.message); setAccount(null) })
    const ended = () => { setNotice('Sesi berakhir. Silakan masuk lagi.'); setAccount(null) }
    window.addEventListener(SESSION_ENDED, ended)
    return () => window.removeEventListener(SESSION_ENDED, ended)
  }, [])
  if (account === undefined) return null
  if (!account) return <Login key={notice} notice={notice} onLogin={(next) => { setNotice(''); setAccount(next) }} />
  return <Workspace account={account} onLogout={() => { localStorage.removeItem('peran'); setAccount(null) }} />
}

function Workspace({ account, onLogout }: { account: Account; onLogout: () => void }) {
  const [role, setRole] = useState<Role>(() => (account.role === 'ADMIN' ? savedRole() : account.role))
  const [changing, setChanging] = useState(false)
  const [version, setVersion] = useState(0)
  const [master, setMaster] = useState(EMPTY)
  const [offline, setOffline] = useState('')
  const [route, setRoute] = useState(readHash)
  const [toast, setToast] = useState<{ id: number; text: string; bad: boolean } | null>(null)
  const [traced, setTraced] = useState<Trace | null>(null)
  const [query, setQuery] = useState('')

  useEffect(() => {
    const change = () => { setRoute(readHash()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      request<Material[]>('master/materials', 'ADMIN'), request<Location[]>('master/locations', 'ADMIN'),
      request<Customer[]>('master/customers', 'ADMIN'), request<Supplier[]>('master/suppliers', 'ADMIN'),
      request<Task[]>('tasks', 'ADMIN'),
    ]).then(([materials, locations, customers, suppliers, tasks]) => {
      if (active) { setMaster({ materials, locations, customers, suppliers, tasks }); setOffline('') }
    }).catch((error: Error) => active && setOffline(error.message))
    return () => { active = false }
  }, [version])

  const notify = useCallback((text: string, bad = false) => setToast({ id: Date.now(), text, bad }), [])
  const send = useCallback(async <T,>(path: string, body: unknown, success: string, method?: string): Promise<T | null> => {
    try {
      const result = await request<T>(path, role, body, method)
      const number = (result as { number?: string } | null)?.number
      notify(number && !success.includes(number) ? `${success} (${number}).` : `${success}.`)
      setVersion((x) => x + 1)
      return result
    } catch (error) {
      notify((error as Error).message, true)
      return null
    }
  }, [role, notify])
  const trace = useCallback((code: string) => {
    request<Trace>(`trace/${encodeURIComponent(code)}`, role).then(setTraced)
      .catch((error: Error) => notify(error.message, true))
  }, [role, notify])
  const app = useMemo<AppContext>(() => ({
    role, version, send, notify, trace, go,
    materials: master.materials, locations: master.locations, customers: master.customers, suppliers: master.suppliers,
  }), [role, version, send, notify, trace, master])

  const search = (event: FormEvent) => { event.preventDefault(); if (query.trim()) trace(query.trim()) }
  const pending = (module: string) => master.tasks
    .filter((x) => x.module === module && (role === 'ADMIN' || x.role === role)).reduce((total, x) => total + x.count, 0)
  const { module, tab } = route
  const logout = () => {
    request('auth/logout', role, {}).then(onLogout).catch((error: Error) => notify(error.message, true))
  }

  return (
    <Context.Provider value={app}>
      <div className="app">
        <aside className="sidebar">
          <div className="brand"><Gem size={22} aria-hidden /><div><strong>Megah ERP</strong><span>PT Megah Abadi</span></div></div>
          <nav aria-label="Modul">
            {MODULES.map(({ name, icon: Icon }) => (
              <button key={name} type="button" className={name === module.name ? 'active' : ''}
                aria-current={name === module.name ? 'page' : undefined} onClick={() => go(name)}>
                <Icon size={18} aria-hidden /><span>{name}</span>
                {pending(name) > 0 && <b title="Pekerjaan menunggu peran ini">{pending(name)}</b>}
              </button>
            ))}
          </nav>
        </aside>
        <main>
          <header className="topbar">
            <form className="search" role="search" onSubmit={search}>
              <Search size={18} aria-hidden />
              <input type="search" aria-label="Telusuri dokumen atau barcode" value={query} onChange={(event) => setQuery(event.target.value)}
                placeholder="Telusuri nomor SO, SPK, PO, invoice, atau barcode" />
            </form>
            <div className="account">
            {account.role !== 'ADMIN' ? <strong>{ROLE_NAMES[role]}</strong> : <label className="role"><span>Bekerja sebagai</span>
              <select value={role} onChange={(event) => {
                const next = event.target.value as Role
                localStorage.setItem('peran', next)
                setRole(next)
              }}>
                {Object.entries(ROLE_NAMES).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
              </select>
            </label>}
              <button type="button" className="icon-button" title="Ganti kata sandi" aria-label="Ganti kata sandi"
                onClick={() => setChanging(true)}><KeyRound size={18} /></button>
              <button type="button" className="button secondary" onClick={logout}><LogOut size={16} aria-hidden />Keluar</button>
            </div>
          </header>
          <div className="page">
            <div className="page-head">
              <h1>{module.name}</h1>
              <span>{longDate()}</span>
            </div>
            {offline && <p className="banner" role="alert">{offline}</p>}
            {module.tabs.length > 0 && <Tabs items={module.tabs} value={tab} onChange={(key) => go(module.name, key)} />}
            {module.view(tab)}
          </div>
        </main>
      </div>
      {changing && (
        <FormModal title="Ganti kata sandi" submit="Simpan" onClose={() => setChanging(false)}
          intro={`Akun ${account.username}. Perangkat lain yang memakai akun ini akan keluar.`}
          fields={[{ name: 'old_password', label: 'Kata sandi lama', type: 'password' },
            { name: 'new_password', label: 'Kata sandi baru', type: 'password', hint: 'Minimal 8 karakter.', minLength: 8 }]}
          onSubmit={async (values) => Boolean(await send('auth/password', values, 'Kata sandi diganti'))} />
      )}
      {traced && <TraceModal key={traced.title} trace={traced} onClose={() => setTraced(null)} />}
      {toast && <Toast key={toast.id} text={toast.text} bad={toast.bad} onDone={() => setToast(null)} />}
    </Context.Provider>
  )
}

function Toast({ text, bad, onDone }: { text: string; bad: boolean; onDone: () => void }) {
  const ref = useRef<HTMLDivElement>(null)
  const done = useRef(onDone)
  useEffect(() => { done.current = onDone })
  useEffect(() => {
    ref.current?.showPopover() // popover agar tetap tampil di atas jendela dialog
    const timer = setTimeout(() => done.current(), bad ? 8000 : 4500)
    return () => clearTimeout(timer)
  }, [bad])
  return <div ref={ref} popover="manual" className={bad ? 'toast bad' : 'toast'} role={bad ? 'alert' : 'status'}>
    <Mascot ring={false} mood={bad ? 'sad' : 'happy'} /><span>{text}</span></div>
}

function TraceModal({ trace, onClose }: { trace: Trace; onClose: () => void }) {
  return (
    <Modal title={trace.title} wide onClose={onClose}>
      <div className="modal-body">
        <ol className="trace">
          {trace.steps.map((x, index) => (
            <li key={index}><strong>{moveName(x.kind)}</strong> <span>{x.number}</span><time>{dateTime(x.at)}</time><p>{x.text}</p></li>
          ))}
        </ol>
        {trace.journals.length > 0 && <>
          <h3 className="sub">Jurnal yang terbentuk</h3>
          <ul className="plain-list">
            {trace.journals.map((x) => <li key={x.number}><span>{x.number} · {x.description}</span><b>{rp(x.amount)}</b></li>)}
          </ul></>}
      </div>
    </Modal>
  )
}
