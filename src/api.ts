export type Role = 'ADMIN' | 'SALES' | 'PPIC' | 'RND' | 'GUDANG' | 'PRODUKSI' | 'PURCHASING' | 'MANAGER' | 'FINANCE'

export const ROLE_NAMES: Record<Role, string> = {
  ADMIN: 'Head Office', SALES: 'Sales Toko', PPIC: 'PPIC', RND: 'R&D', GUDANG: 'Gudang',
  PRODUKSI: 'Produksi', PURCHASING: 'Purchasing', MANAGER: 'Manager', FINANCE: 'Finance',
}

export interface Account { username: string; role: Role }

/** Dikirim ke window saat server menolak karena sesi login habis. */
export const SESSION_ENDED = 'erp:sesi-habis'

export async function request<T>(path: string, role: Role, body?: unknown, method?: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/${path}`, {
      method: method ?? (body === undefined ? 'GET' : 'POST'),
      headers: { 'Content-Type': 'application/json', 'X-Role': role },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('Server tidak dapat dihubungi. Pastikan backend sedang berjalan.')
  }
  const data = await response.json().catch(() => null)
  if (response.ok) return data as T
  if (response.status === 401 && path !== 'auth/login') window.dispatchEvent(new Event(SESSION_ENDED))
  const detail = data?.detail
  if (Array.isArray(detail)) {
    const first = detail[0]
    throw new Error(`Isian ${first?.loc?.at(-1) ?? ''} tidak valid: ${first?.msg ?? ''}`)
  }
  throw new Error(typeof detail === 'string' ? detail : `Server gagal memproses permintaan (${response.status}).`)
}

// ---------- Bentuk data ----------
export interface Material {
  id: number; code: string; name: string; category: 'RM' | 'SC' | 'FG'; family: string; kadar: string
  standard_weight: number; base_uom: string; alt_uom: string; standard_price: number
  lead_time_days: number; min_stock: number; on_hand: number; available: number
}
export interface Location { id: number; code: string; name: string; location_type: string }
export interface Customer {
  id: number; code: string; name: string; customer_type: string; payment_terms_days: number
  credit_limit: number; receivable: number; exposure: number; orders: number; revenue: number
}
export interface Supplier { id: number; code: string; name: string; category: string; payment_terms_days: number }
export interface Stock {
  lot_id: number; lot: string; material_id: number; code: string; material: string; category: string
  location_id: number; location: string; location_type: string; quantity: number; uom: string
  alt_uom: string; alt_quantity: number | null; weight: number; kadar: string; value: number; source: string
}
export interface OrderLine {
  material_id: number; material: string; uom: string; lot_id: number | null; lot: string | null
  quantity: number; weight_gram: number; price_per_gram: number; making_charge: number; unit_price: number
}
export interface Order {
  id: number; number: string; quotation: string | null; status: string; customer: string; location: string
  note: string; created_at: string; total: number; lines: OrderLine[]
}
export interface Receipt extends Order { billing: string; tax: number; grand_total: number }
export interface ScanResult {
  lot_number: string; material_id: number; material: string; kadar: string; weight_gram: number
  price_per_gram: number; making_charge: number; unit_price: number
  stocks: { location_id: number; location: string; quantity: number }[]
}
export interface Delivery {
  id: number; number: string; order: string; customer: string; location: string
  created_at: string; status: string; total: number
}
export interface Billing {
  id: number; number: string; order: string; customer: string; created_at: string; due_date: string
  total: number; open: number; status: string; days_overdue: number
}
export interface Need { material_id: number; material: string; uom: string; quantity: number; lot_id?: number | null }
export interface Spk {
  id: number; number: string; material: string; uom: string; quantity: number; status: string
  start_date: string; finish_date: string; ops_done: number; operations: string[]; needs: Need[]; note: string
  good_qty: number; scrap_qty: number; standard_weight: number; actual_weight: number
  material_weight: number; material_cost: number; loss_gram: number | null; late: boolean
}
export interface Bom {
  id: number | null; material_id: number; code: string; name: string; family: string; status: string; weight: number
  standard_weight: number; routing: { name: string; minutes: number }[]
  lines: { component_id: number; component: string; uom: string; quantity: number; weight: number }[]
}
export interface MrpResult {
  created: string[]
  rows: {
    material_id: number; code: string; name: string; uom: string; gross: number; min_stock: number
    stock: number; supply: number; net: number; document: string; message: string
  }[]
}
export interface Capacity {
  weeks: string[]
  centers: { code: string; name: string; capacity_hours: number; weeks: { hours: number; percent: number }[] }[]
}
export interface Requisition {
  id: number; number: string; material: string; uom: string; quantity: number; source: string; status: string
  note: string; standard_price: number; lead_time_days: number; created_at: string
}
export interface PurchaseOrder {
  id: number; number: string; requisition: string; supplier: string; material: string; uom: string; alt_uom: string
  quantity: number; received: number; invoiced: number; unit_price: number; total: number
  due_date: string; status: string; days_late: number
}
export interface VendorInvoice {
  id: number; number: string; vendor_ref: string; po: string; supplier: string; quantity: number; uom: string
  unit_price: number; amount: number; open: number; due_date: string; status: string
  block_reason: string; days_overdue: number
}
export interface Transfer {
  id: number; number: string; material_id: number; material: string; uom: string; quantity: number
  lot: string | null; from: string | null; to: string; to_location_id: number; status: string; created_at: string
}
export interface StockCount {
  id: number; number: string; location: string; status: string; created_at: string
  lines: { id: number; lot: string; material: string; uom: string; system: number | null; counted: number | null }[]
}
export interface Movement {
  id: number; reference: string; type: string; lot: string; material: string; quantity: number; uom: string
  from: string; to: string; note: string; created_at: string
}
export interface MetalPrice { kadar: string; price: number; valid_from: string; previous: number | null }
export interface Journal {
  id: number; number: string; posted_at: string; area: string; ref: string; description: string
  items: { account: string; name: string; debit: number; credit: number }[]
}
export interface AccountRow { code: string; name: string; amount: number }
export interface Statements {
  revenue: AccountRow[]; expense: AccountRow[]; profit: number
  assets: AccountRow[]; liabilities: AccountRow[]; equity: AccountRow[]
  total_assets: number; total_liabilities_equity: number
}
export interface Task { role: Role; role_name: string; module: string; tab: string; label: string; count: number }
export interface Dashboard {
  monthly: { month: string; revenue: number }[]
  revenue: number; previous_revenue: number; receivable: number; overdue: number
  open_orders: number; open_orders_value: number; waiting_stock: number; active_spk: number; late_spk: number
  by_location: { name: string; revenue: number }[]
  low_stock: { name: string; stock: number; min_stock: number; uom: string }[]
  activities: { id: number; role: string; module: string; text: string; reference: string; created_at: string }[]
}
export interface Trace {
  title: string
  steps: { kind: string; number: string; at: string; text: string }[]
  journals: { number: string; description: string; amount: number }[]
}
export interface Allocation { lot_id: number; location_id: number; quantity: number }
