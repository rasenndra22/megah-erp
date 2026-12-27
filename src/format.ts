export const rp = (value: number) => `Rp ${Math.round(value).toLocaleString('id-ID')}`
export const num = (value: number) => value.toLocaleString('id-ID', { maximumFractionDigits: 3 })
export const compactRp = (value: number) =>
  Math.abs(value) >= 1e9 ? `Rp ${(value / 1e9).toLocaleString('id-ID', { maximumFractionDigits: 2 })} M`
    : Math.abs(value) >= 1e6 ? `Rp ${(value / 1e6).toLocaleString('id-ID', { maximumFractionDigits: 1 })} jt`
      : rp(value)

const parse = (value: string) => new Date(value.length === 10 ? `${value}T00:00:00` : value)
export const date = (value: string) =>
  parse(value).toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' })
export const dateTime = (value: string) =>
  parse(value).toLocaleString('id-ID', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export const longDate = () =>
  new Date().toLocaleDateString('id-ID', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })

/** Tanggal lokal dalam format input date, ditambah sejumlah hari. */
export const isoDay = (offset = 0) => {
  const day = new Date()
  day.setDate(day.getDate() + offset)
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`
}

type Tone = 'good' | 'wait' | 'bad' | 'info' | 'plain'
const STATUS: Record<string, [string, Tone]> = {
  QUOTATION: ['Quotation', 'plain'], SIAP_KIRIM: ['Siap dikirim', 'info'], MENUNGGU_STOK: ['Menunggu stok', 'wait'],
  DIKIRIM: ['Dikirim, belum ditagih', 'info'], DITAGIH: ['Sudah ditagih', 'wait'], LUNAS: ['Lunas', 'good'],
  BATAL: ['Batal', 'plain'], TERBUKA: ['Belum lunas', 'wait'], DIBLOKIR: ['Diblokir', 'bad'],
  DITOLAK: ['Ditolak', 'bad'], DIRENCANAKAN: ['Direncanakan', 'plain'], DIRILIS: ['Dirilis', 'info'],
  DIKERJAKAN: ['Dikerjakan', 'info'], MENUNGGU_TERIMA: ['Menunggu masuk gudang', 'wait'], SELESAI: ['Selesai', 'good'],
  DIAJUKAN: ['Menunggu persetujuan', 'wait'], DISETUJUI: ['Disetujui', 'info'], MENJADI_PO: ['Sudah jadi PO', 'good'],
  MENUNGGU_RILIS: ['Menunggu rilis Manager', 'wait'], DITERIMA: ['Diterima', 'good'], DIMINTA: ['Diminta', 'wait'],
  DALAM_PERJALANAN: ['Dalam perjalanan', 'info'], DIHITUNG: ['Sedang dihitung', 'info'],
  MENUNGGU_PERSETUJUAN: ['Menunggu persetujuan', 'wait'], DIPOSTING: ['Diposting', 'good'],
  FINAL: ['Final', 'good'], SEMENTARA: ['Sementara', 'wait'], BELUM_ADA: ['Belum ada BOM', 'bad'],
}
export const status = (code: string): [string, Tone] => STATUS[code] ?? [code, 'plain']

const MOVES: Record<string, string> = {
  SALDO_AWAL: 'Saldo awal', PENGIRIMAN: 'Pengiriman ke customer', KELUAR_SPK: 'Dipakai produksi',
  TERIMA_PRODUKSI: 'Hasil produksi masuk', TERIMA_PO: 'Terima dari vendor', RETUR_VENDOR: 'Retur ke vendor',
  TRANSFER_KIRIM: 'Transfer dikirim', TRANSFER_TERIMA: 'Transfer diterima', KELUAR_LAIN: 'Pengeluaran lain',
  SELISIH_OPNAME: 'Selisih opname', PESANAN: 'Pesanan', INVOICE: 'Invoice', PEMBAYARAN: 'Pembayaran', PR: 'PR',
  PO: 'PO', FAKTUR: 'Faktur vendor', 'BAYAR VENDOR': 'Bayar vendor', SPK: 'SPK', MATERIAL: 'Material', ASAL: 'Asal lot', LOT: 'Lot',
}
export const moveName = (code: string) => MOVES[code] ?? code
