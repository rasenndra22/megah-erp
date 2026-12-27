"""Buat ulang semua akun dengan sandi baru: `npm run akun:reset`. Data transaksi tidak berubah."""
from .database import Base, SessionLocal, engine
from .services.auth import ACCOUNT_FILE, create_accounts

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        create_accounts(session)
    print(f"Akun dibuat ulang. Sandi baru ada di {ACCOUNT_FILE}")
