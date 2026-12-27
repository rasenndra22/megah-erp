"""Siapkan database online sekali saja: tabel, dataset, dan akun baru.

Alamat database dibaca dari DATABASE_URL di `backend/.env.online`. Sandi akun dicatat di `backend/akun_online.txt`.
Database yang sudah berisi akun tidak diubah.
"""
import sys

from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import dataset
from .database import BACKEND_DIR, Base, make_engine
from .models import User
from .services.auth import create_accounts

ACCOUNT_FILE = BACKEND_DIR / "akun_online.txt"


def main() -> None:
    url = dotenv_values(BACKEND_DIR / ".env.online").get("DATABASE_URL")
    if not url or url.startswith("sqlite"):
        sys.exit("Isi DATABASE_URL PostgreSQL di backend/.env.online terlebih dahulu.")
    engine = make_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False, expire_on_commit=False) as session:
        if session.scalar(select(User.id).limit(1)) is not None:
            sys.exit("Database online sudah berisi akun. Tidak ada yang diubah.")
        dataset.reset(session)
        create_accounts(session, ACCOUNT_FILE)
    print(f"Database online siap. Sandi akun ada di {ACCOUNT_FILE}")


if __name__ == "__main__":
    main()
