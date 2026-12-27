"""Akun, kata sandi, dan sesi login."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import BACKEND_DIR
from ..models import LoginFailure, LoginSession, User
from .core import fail

ROLES = {
    "ADMIN": "Head Office", "SALES": "Sales Toko", "PPIC": "PPIC", "RND": "R&D", "GUDANG": "Gudang",
    "PRODUKSI": "Produksi", "PURCHASING": "Purchasing", "MANAGER": "Manager", "FINANCE": "Finance",
}
ACCOUNT_FILE = BACKEND_DIR / "akun_demo.txt"
SESSION_HOURS = 12
MAX_FAILURES, LOCK_SECONDS = 5, 60
WORDS = ("emas", "perak", "cincin", "gelang", "kalung", "liontin", "anting", "mutiara", "rubi", "safir",
         "zamrud", "topas", "opal", "giok", "intan", "permata", "bros", "rantai", "kilau", "logam")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), bytes.fromhex(digest))


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_accounts(s: Session, path: Path = ACCOUNT_FILE) -> None:
    """Buat ulang satu akun per peran dengan sandi acak, lalu catat sandinya di `path`."""
    s.execute(delete(LoginFailure))
    s.execute(delete(LoginSession))
    s.execute(delete(User))
    lines = ["Akun awal Megah ERP. Jangan dibagikan ke publik atau diunggah ke Git.",
             "Sandi yang diganti lewat aplikasi tidak ikut berubah di file ini.", "",
             f"{'Peran':<14}{'Username':<14}Sandi"]
    for role, name in ROLES.items():
        username = "headoffice" if role == "ADMIN" else role.lower()
        password = f"{secrets.choice(WORDS)}-{secrets.choice(WORDS)}-{secrets.randbelow(9000) + 1000}"
        s.add(User(username=username, role=role, password_hash=hash_password(password)))
        lines.append(f"{name:<14}{username:<14}{password}")
    s.flush()
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    s.commit()


def login(s: Session, username: str, password: str) -> tuple[User, str]:
    username = username.strip().lower()
    user = s.scalar(select(User).where(User.username == username).with_for_update())
    failure = s.get(LoginFailure, username) if user else None
    if failure and failure.locked_until and failure.locked_until > datetime.now():
        fail("Terlalu banyak percobaan. Tunggu satu menit lalu coba lagi.", 429)
    if user is None or not verify_password(password, user.password_hash):
        if user:  # hanya akun yang ada, supaya catatan ini tidak bisa membengkak
            if failure is None:
                failure = LoginFailure(username=username, count=0)
                s.add(failure)
            failure.count += 1
            failure.locked_until = None
            if failure.count >= MAX_FAILURES:
                failure.count, failure.locked_until = 0, datetime.now() + timedelta(seconds=LOCK_SECONDS)
            s.commit()
        fail("Username atau kata sandi salah.", 401)
    if failure:
        s.delete(failure)
    s.execute(delete(LoginSession).where(LoginSession.expires_at < datetime.now()))
    token = secrets.token_urlsafe(32)
    s.add(LoginSession(token_hash=_digest(token), user_id=user.id,
                       expires_at=datetime.now() + timedelta(hours=SESSION_HOURS)))
    s.commit()
    return user, token


def user_of(s: Session, token: str | None) -> User | None:
    if not token:
        return None
    return s.scalar(select(User).join(LoginSession, LoginSession.user_id == User.id).where(
        LoginSession.token_hash == _digest(token), LoginSession.expires_at > datetime.now()))


def logout(s: Session, token: str | None) -> None:
    if token:
        s.execute(delete(LoginSession).where(LoginSession.token_hash == _digest(token)))
        s.commit()


def change_password(s: Session, user: User, token: str, old: str, new: str) -> None:
    """Ganti sandi dan keluarkan perangkat lain yang memakai akun ini."""
    if not verify_password(old, user.password_hash):
        fail("Kata sandi lama salah.", 422)
    user.password_hash = hash_password(new)
    s.execute(delete(LoginSession).where(LoginSession.user_id == user.id, LoginSession.token_hash != _digest(token)))
    s.commit()
