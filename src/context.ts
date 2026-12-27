import { createContext, useContext, useEffect, useState } from 'react'
import { request, type Customer, type Location, type Material, type Role, type Supplier } from './api'

export interface AppContext {
  role: Role
  /** Bertambah setiap kali data berubah, sehingga semua tabel memuat ulang. */
  version: number
  materials: Material[]
  locations: Location[]
  customers: Customer[]
  suppliers: Supplier[]
  /** Kirim aksi ke server. Mengembalikan null bila ditolak (pesan sudah ditampilkan). */
  send: <T = Record<string, unknown>>(path: string, body: unknown, success: string, method?: string) => Promise<T | null>
  notify: (text: string, bad?: boolean) => void
  trace: (code: string) => void
  go: (module: string, tab?: string) => void
}

export const Context = createContext<AppContext | null>(null)

export function useApp(): AppContext {
  const value = useContext(Context)
  if (!value) throw new Error('Komponen harus berada di dalam aplikasi')
  return value
}

export const can = (role: Role, roles: Role[]) => role === 'ADMIN' || roles.includes(role)

/** Ambil data dan muat ulang otomatis setelah ada aksi. */
export function useData<T>(path: string): { data: T | null; error: string } {
  const { role, version } = useApp()
  const [state, setState] = useState<{ path: string; data: T | null; error: string }>({ path, data: null, error: '' })
  useEffect(() => {
    let active = true
    request<T>(path, role)
      .then((data) => active && setState({ path, data, error: '' }))
      .catch((error: Error) => active && setState({ path, data: null, error: error.message }))
    return () => { active = false }
  }, [path, role, version])
  return state.path === path ? state : { data: null, error: '' }
}
