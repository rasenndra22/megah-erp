import os
import time
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(BACKEND_DIR / 'megah_erp.db').as_posix()}",
)

ONLINE = bool(os.getenv("VERCEL"))
if ONLINE and hasattr(time, "tzset"):  # jam server Vercel memakai UTC, tanggal transaksi memakai WIB
    os.environ["TZ"] = "Asia/Jakarta"
    time.tzset()


def make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    for prefix in ("postgres://", "postgresql://"):  # bentuk alamat yang diberikan penyedia database
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    # Tanpa prepared statement supaya cocok dengan connection pooler; pre_ping karena database bisa tertidur.
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2, pool_recycle=240,
                         connect_args={"prepare_threshold": None, "connect_timeout": 15})


engine = make_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass
