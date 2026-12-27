import { X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ROLE_NAMES, type Role } from './api'
import { can, useApp } from './context'
import { status } from './format'

export function Pill({ code }: { code: string }) {
  const [label, tone] = status(code)
  return <span className={`pill ${tone}`}>{label}</span>
}

export function Panel({ title, hint, actions, children }: {
  title: string; hint?: string; actions?: ReactNode; children: ReactNode
}) {
  return (
    <section className="panel">
      <header className="panel-head">
        <div><h2>{title}</h2>{hint && <p>{hint}</p>}</div>
        {actions && <div className="actions">{actions}</div>}
      </header>
      {children}
    </section>
  )
}

/** Tombol kerja. Bila perannya tidak sesuai, tampilkan siapa yang harus mengerjakan. */
export function Act({ roles, children, onClick, kind = 'primary' }: {
  roles: Role[]; children: ReactNode; onClick: () => void; kind?: 'primary' | 'secondary' | 'danger'
}) {
  const { role } = useApp()
  if (!can(role, roles)) {
    return kind === 'primary' ? <span className="waiting">Bagian {roles.map((r) => ROLE_NAMES[r]).join(' / ')}</span> : null
  }
  return <button type="button" className={`button ${kind}`} onClick={onClick}>{children}</button>
}

export function DocLink({ code }: { code: string | null }) {
  const { trace } = useApp()
  if (!code) return <>–</>
  return <button type="button" className="doc-link" title="Lihat alur dokumen" onClick={() => trace(code)}>{code}</button>
}

export interface Column<T> { head: string; cell: (row: T) => ReactNode; right?: boolean }

export function Table<T>({ rows, columns, id, empty, error, search, page = 12 }: {
  rows: T[] | null; columns: Column<T>[]; id: (row: T) => string | number; empty: string; error?: string
  search?: (row: T) => string; page?: number
}) {
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(page)
  if (error) return <p className="empty bad-text">{error}</p>
  if (!rows) return <p className="empty">Memuat data…</p>
  const words = query.trim().toLowerCase()
  const found = search && words ? rows.filter((row) => search(row).toLowerCase().includes(words)) : rows
  return (
    <>
      {search && rows.length > 6 && (
        <input className="table-search" type="search" aria-label="Cari di tabel ini" placeholder="Cari di tabel ini"
          value={query} onChange={(event) => setQuery(event.target.value)} />
      )}
      {found.length === 0 ? <p className="empty">{words ? 'Tidak ada yang cocok.' : empty}</p> : (
        <div className="table-wrap">
          <table>
            <thead><tr>{columns.map((c, i) => <th key={i} className={c.right ? 'right' : ''}>{c.head}</th>)}</tr></thead>
            <tbody>
              {found.slice(0, limit).map((row) => (
                <tr key={id(row)}>{columns.map((c, i) => <td key={i} className={c.right ? 'right' : ''}>{c.cell(row)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {found.length > limit && (
        <button type="button" className="more" onClick={() => setLimit(limit + 30)}>
          Tampilkan lagi ({found.length - limit} tersisa)
        </button>
      )}
    </>
  )
}

export function Tabs({ items, value, onChange }: {
  items: [string, string][]; value: string; onChange: (key: string) => void
}) {
  return (
    <nav className="tabs" aria-label="Bagian modul">
      {items.map(([key, label]) => (
        <button key={key} type="button" className={key === value ? 'active' : ''}
          aria-current={key === value ? 'page' : undefined} onClick={() => onChange(key)}>{label}</button>
      ))}
    </nav>
  )
}

export function Modal({ title, wide, onClose, children }: {
  title: string; wide?: boolean; onClose: () => void; children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog ref={ref} className={wide ? 'modal wide' : 'modal'} aria-label={title}
      onCancel={(event) => { event.preventDefault(); onClose() }}>
      <header><h2>{title}</h2><button type="button" className="icon-button" aria-label="Tutup" onClick={onClose}><X size={18} /></button></header>
      {children}
    </dialog>
  )
}

export interface Field {
  name: string; label: string; type?: 'text' | 'password' | 'number' | 'date' | 'select' | 'textarea' | 'file'
  options?: [string | number, string][]; value?: string | number; hint?: string; optional?: boolean
  min?: number; max?: number; minLength?: number; step?: number | 'any'
}
export type FormValues = Record<string, string>

/** Formulir umum: `onSubmit` mengembalikan true bila berhasil sehingga jendela ditutup. */
export function FormModal({ title, intro, fields, submit, onSubmit, onClose }: {
  title: string; intro?: ReactNode; fields: Field[]; submit: string
  onSubmit: (values: FormValues) => Promise<boolean>; onClose: () => void
}) {
  const [busy, setBusy] = useState(false)
  const handle = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const values: FormValues = {}
    for (const field of fields) {
      const value = form.get(field.name)
      values[field.name] = value instanceof File ? await value.text() : String(value ?? '')
    }
    setBusy(true)
    const done = await onSubmit(values)
    setBusy(false)
    if (done) onClose()
  }
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={handle}>
        {intro && <div className="intro">{intro}</div>}
        <div className="fields">{fields.map((field) => <FieldInput key={field.name} field={field} />)}</div>
        <footer>
          <button type="button" className="button secondary" onClick={onClose}>Batal</button>
          <button type="submit" className="button primary" disabled={busy}>{busy ? 'Menyimpan…' : submit}</button>
        </footer>
      </form>
    </Modal>
  )
}

function FieldInput({ field }: { field: Field }) {
  const { name, label, type = 'text', options, value, hint, optional, min, max, minLength, step } = field
  const common = { name, defaultValue: value, required: !optional }
  return (
    <label className="field">
      <span>{label}{optional && <small> (opsional)</small>}</span>
      {type === 'select' ? (
        <select {...common}>{options?.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select>
      ) : type === 'textarea' ? <textarea rows={3} {...common} />
        : type === 'file' ? <input type="file" name={name} accept=".csv,text/csv" required />
          : <input type={type} min={min} max={max} minLength={minLength} step={type === 'number' ? step ?? 'any' : undefined} {...common} />}
      {hint && <small>{hint}</small>}
    </label>
  )
}
