# Megah ERP

ERP PT Megah Abadi yang menggabungkan dua blueprint: penjualan dan keuangan (SD + FI) dengan material dan
produksi (MM + PP). Frontend memakai React dan TypeScript, backend memakai FastAPI dan SQLite.

## Menjalankan

Buka dua terminal di folder proyek:

```powershell
npm run dev:api   # API di http://127.0.0.1:8000
npm run dev       # aplikasi di http://localhost:5173
```

Pemasangan pertama kali:

```powershell
npm install
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

Database `backend/megah_erp.db` dibuat otomatis dari dataset saat API pertama kali dijalankan. Untuk memakai
PostgreSQL, isi `DATABASE_URL` di `backend/.env`.

## Kerja kelompok lewat GitHub

1. Terima undangan repo dari email atau notifikasi GitHub.
2. Unduh proyek: `git clone <alamat repo>`, lalu ikuti bagian **Menjalankan** di atas. Perlu Node.js dan Python 3.12.
3. Sebelum mulai kerja: `git checkout main`, `git pull`, lalu `git checkout -b nama-perubahan`.
4. Setelah selesai: `git add .`, `git commit -m "feat: isi perubahan"`, `git push -u origin nama-perubahan`.
5. Buka repo di GitHub, tekan **Compare & pull request**, minta satu teman memeriksa, lalu gabungkan ke `main`.

- Tiap laptop punya database dan sandi sendiri. Sandinya muncul di `backend/akun_demo.txt` setelah API pertama kali jalan.
- Sandi dan alamat database online tidak ada di repo. Jangan pernah commit file `.env`.
- Perubahan di GitHub belum otomatis masuk ke website online. Pemilik proyek Vercel yang memasangnya.

## Dataset

Semua data awal ada di satu file, `backend/data/dataset_erp.csv`. Kolom `jenis` menentukan isi barisnya:

| Kelompok | Jenis |
|---|---|
| Data master | AKUN, LOKASI, CUSTOMER, VENDOR, MATERIAL, HARGA_LOGAM, WORK_CENTER, ROUTING, BOM |
| Saldo awal | STOK |
| Transaksi | PENJUALAN, PEMBELIAN, PRODUKSI, TRANSFER, FORECAST |

Baris transaksi dijalankan ulang menurut tanggal lewat aturan yang sama dengan aplikasi. Stok, jurnal, dan angka
dashboard karena itu selalu berasal dari sumber yang sama. Beberapa baris PENJUALAN dengan `kode` yang sama
menjadi satu pesanan.

Setelah mengubah CSV, login sebagai `headoffice` lalu tekan **Muat ulang data demo** di Dashboard. Transaksi yang
dibuat lewat aplikasi akan terhapus. Jika CSV salah, aplikasi menyebut nomor barisnya dan data lama tetap ada.
File yang disimpan Excel dengan pemisah titik koma dan tanggal `31/07/2026` juga dapat dibaca.

## Login

Setiap peran punya satu akun. Saat API pertama kali dijalankan, sandi acaknya dicatat di `backend/akun_demo.txt`.
File itu tidak ikut Git dan jangan dibagikan ke publik.

- Username: `headoffice`, `sales`, `ppic`, `rnd`, `gudang`, `produksi`, `purchasing`, `manager`, `finance`.
- Sandi bisa diganti lewat ikon kunci di kanan atas. File catatan tidak ikut berubah.
- Lupa sandi: jalankan `npm run akun:reset`. Semua akun mendapat sandi baru, data transaksi tetap.
- Sesi berlaku 12 jam. Lima kali salah sandi mengunci akun selama satu menit.
- **Muat ulang data demo** tidak menghapus akun.

## Versi online

https://megah-erp-phi.vercel.app, tidak bergantung pada laptop. Tampilan dan API ada di Vercel (`vercel.json`),
database PostgreSQL di Neon. Datanya terpisah dari versi di laptop.

- Sandi akun online ada di `backend/akun_online.txt`, alamat databasenya di `backend/.env.online`. Keduanya rahasia.
- Memasang perubahan kode: `npx vercel@latest deploy --prod`. File di `.vercelignore` tidak ikut diunggah.
- Mengisi database baru yang masih kosong: `cd backend`, lalu `.venv\Scripts\python.exe -m app.siapkan_online`.

## Membagikan lewat ngrok

Jalankan API, lalu:

```powershell
npm run build
npm run preview                              # port 4173
ngrok http 4173 --host-header=rewrite
```

Pakai port 4173, jangan 5173. Port 5173 adalah server pengembangan yang ikut menyajikan kode sumber proyek.

## Siapa mengerjakan apa

Peran mengikuti akun yang login. Backend menolak aksi yang bukan bagian peran tersebut. Hanya Head Office yang dapat
memilih peran lain di kanan atas, supaya satu orang bisa mendemokan seluruh alur.

| Peran | Tindakan |
|---|---|
| Sales Toko | Kasir dengan scan, quotation, sales order, minta dan terima transfer |
| PPIC | Forecast, MRP, jadwal dan rilis SPK, ajukan PR |
| R&D | Susun dan sahkan BOM |
| Gudang | Kirim pesanan, keluarkan material, terima barang, retur, transfer, opname, label barcode |
| Produksi | Konfirmasi tiap tahap SPK, jumlah hasil, dan berat aktual |
| Purchasing | Buat PO, kelola vendor |
| Manager | Setujui PR, PO di atas Rp100 juta, faktur yang diblokir, dan selisih opname |
| Finance | Invoice, pembayaran, faktur vendor, harga logam, batas kredit, laporan |
| Head Office | Semua tindakan dan muat ulang data demo |

## Contoh alur untuk demo

1. PPIC: Production > MRP & kapasitas > **Jalankan MRP**. Pesanan 60 Kalung Perak Lintang yang kekurangan stok
   menghasilkan SPK.
2. Gudang: Procurement > Purchase Order > PO-2612-003 (Rantai S Link Perak) > **Terima barang**. Tanpa ini rantai kurang
   7 pcs dan SPK ditolak saat dirilis.
3. PPIC: Production > SPK > **Rilis**.
4. Gudang: **Keluarkan material**, lalu scan atau klik barcode.
5. Produksi: selesaikan tiga tahap, isi jumlah 29 dan berat aktual 12,9 gram.
6. Gudang: **Terima hasil**. Pesanan berubah menjadi Siap dikirim.
7. Gudang: Sales > Pengiriman > **Ambil dan kirim**.
8. Finance: **Buat invoice**, lalu **Terima pembayaran**.
9. Ketik nomor SO di kolom pencarian untuk melihat seluruh alur dan jurnalnya.

## Batasan

- Satu akun dipakai bersama oleh satu peran, belum per orang.
- Semua akun dapat melihat semua modul. Yang dibatasi adalah tindakannya.
- Dataset adalah data buatan, termasuk harga logam.
- PPN 1,1% adalah asumsi dan perlu dicocokkan dengan aturan yang berlaku.
- HPP hanya berisi biaya material. Upah dan overhead termasuk modul CO, di luar lingkup blueprint.
- Barcode berlaku per lot, bukan per buah.

## Pemeriksaan

```powershell
npm run lint
npm run build
cd backend; .venv\Scripts\python.exe -m pytest -q
```
