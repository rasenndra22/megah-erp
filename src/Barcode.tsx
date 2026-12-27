import JsBarcode from 'jsbarcode'
import { useEffect, useRef } from 'react'
import type { Stock } from './api'
import { num } from './format'
import { Modal } from './ui'

export function BarcodeLabel({ stock, onClose }: { stock: Stock; onClose: () => void }) {
  const ref = useRef<SVGSVGElement>(null)
  useEffect(() => {
    if (ref.current) JsBarcode(ref.current, stock.lot, { format: 'CODE128', height: 60, width: 1.6, fontSize: 14, margin: 8 })
  }, [stock.lot])
  return (
    <Modal title="Label barcode" onClose={onClose}>
      <div className="label printable">
        <strong>PT Megah Abadi</strong>
        <span>{stock.material}</span>
        <svg ref={ref} role="img" aria-label={`Barcode ${stock.lot}`} />
        <span>{stock.kadar && `Kadar ${stock.kadar} · `}{num(stock.weight)} gr/{stock.uom}</span>
      </div>
      <footer>
        <button type="button" className="button secondary" onClick={onClose}>Tutup</button>
        <button type="button" className="button primary" onClick={() => window.print()}>Cetak label</button>
      </footer>
    </Modal>
  )
}
