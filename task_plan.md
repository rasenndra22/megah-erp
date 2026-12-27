# Task Plan: Megah ERP terintegrasi (gabungan 2 blueprint)

## Goal
Satu website ERP PT Megah Abadi (SD+FI kelompok Rasendra + MM+PP Einherjar) dengan satu dataset CSV dan
aksi kerja nyata per peran di setiap modul.

## Phases
- [x] 1. Arsip versi lama ke `_arsip/versi-1`
- [x] 2. Backend: model sesuai ERD, layanan proses, jurnal otomatis, peran
- [x] 3. Dataset tunggal `backend/data/dataset_erp.csv` + seed lewat layanan proses
- [x] 4. Tes backend alur penuh
- [x] 5. Frontend interaktif per modul
- [x] 6. Uji di browser, README, .gitignore
- [x] 7. Login per peran (sesi cookie), tes `test_auth.py`
- [x] 8. Maskot cincin berlian dan animasi (`src/Mascot.tsx`, `src/motion.css`), CSS tanpa library
- [x] 9. Online di Vercel + Neon (`vercel.json`, `app/siapkan_online.py`), diuji di PostgreSQL

## Decisions Made
- Database baru `backend/megah_erp.db`; `erp_demo.db` lama tidak disentuh.
- Peran mengikuti akun yang login. Header X-Role hanya berlaku untuk Head Office.
- Sandi awal acak di `backend/akun_demo.txt` (di luar Git), bukan di dataset.
- Barcode = nomor lot (sesuai entitas LOT di ERD).
- HPP hanya biaya material; modul CO di luar lingkup blueprint.

## Errors Encountered
- Vite menolak dua dev server pada proyek yang sama: uji browser memakai hasil build di port terpisah.
- Faktur ganda mungkin terjadi saat faktur PO masih diblokir: ditolak di `create_invoice`, ada tesnya.

## Status
Selesai 2026-12-26. 25 tes API lulus; alur 9 peran dijalankan lewat Edge.
