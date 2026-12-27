import { Banknote, Boxes, Calculator, Factory, Gem, ShoppingBag, Truck, type LucideIcon } from 'lucide-react'
import { useState, type CSSProperties, type FormEvent } from 'react'
import { request, type Account } from './api'
import { Mascot, type Mood } from './Mascot'

const FLOW: [string, LucideIcon][] = [
  ['Pesanan', ShoppingBag], ['MRP', Calculator], ['Produksi', Factory], ['Gudang', Boxes], ['Kirim', Truck], ['Invoice', Banknote],
]
const LINES: Record<Mood, string> = {
  idle: 'Halo! Masuk dulu, yuk.', happy: 'Eh, sandinya kelihatan, lho.', hide: 'Tenang, aku tutup mata.',
  think: 'Sebentar, aku cek dulu.', sad: 'Belum berhasil. Coba lagi, ya.',
}

export function Login({ notice, onLogin }: { notice: string; onLogin: (account: Account) => void }) {
  const [error, setError] = useState(notice)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [visible, setVisible] = useState(false)
  const [secret, setSecret] = useState(false)
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    try {
      onLogin(await request<Account>('auth/login', 'ADMIN', { username: form.get('username'), password: form.get('password') }))
    } catch (reason) {
      setError((reason as Error).message)
      setFailed(true)
      setBusy(false)
    }
  }
  const mood: Mood = busy ? 'think' : failed ? 'sad' : visible ? 'happy' : secret ? 'hide' : 'idle'
  return (
    <main className="login">
      <section className="stage">
        <svg className="facets" viewBox="0 0 600 800" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          {['0,0 330,0 120,250', '330,0 600,0 600,310', '330,0 600,310 120,250', '0,520 210,800 0,800', '600,310 600,800 390,600', '210,800 600,800 390,600']
            .map((points, index) => <polygon key={points} points={points} style={{ animationDelay: `${index * -1.3}s` }} />)}
        </svg>
        <div className="brand"><Gem size={26} aria-hidden /><div><strong>Megah ERP</strong><span>PT Megah Abadi</span></div></div>
        <div className="stage-hero" aria-hidden="true">
          <span key={mood} className="bubble">{LINES[mood]}</span>
          <Mascot mood={mood} />
        </div>
        <div className="stage-foot">
          <p>Dari pesanan toko sampai laporan keuangan.</p>
          <ol className="flow">
            {FLOW.map(([name, Icon], index) => (
              <li key={name} style={{ '--i': index } as CSSProperties}><i><Icon size={17} aria-hidden /></i>{name}</li>
            ))}
          </ol>
        </div>
      </section>
      <div className="login-side">
        <form className="panel" onSubmit={(event) => void submit(event)} onChange={() => setFailed(false)}>
          <h1>Masuk</h1>
          {error && <p className="banner" role="alert">{error}</p>}
          <label className="field"><span>Username</span>
            <input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} required autoFocus /></label>
          <label className="field"><span>Kata sandi</span>
            <input name="password" type={visible ? 'text' : 'password'} autoComplete="current-password" required
              onFocus={() => setSecret(true)} onBlur={() => setSecret(false)} /></label>
          <label className="check"><input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} />
            Tampilkan kata sandi</label>
          <button type="submit" className="button primary" disabled={busy}>{busy ? 'Memeriksa…' : 'Masuk'}</button>
        </form>
      </div>
    </main>
  )
}
