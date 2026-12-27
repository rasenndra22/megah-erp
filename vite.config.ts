import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Server dev menyajikan isi folder proyek, jadi file sandi dan database harus ditolak.
    fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/akun_*.txt', '**/Akun Login*.pdf', '**/*.db', '**/*.db-*'] },
    proxy: {
      '/api': process.env.API_URL ?? 'http://127.0.0.1:8000',
    },
  },
})
