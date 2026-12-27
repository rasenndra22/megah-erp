"""Sesi database, pengguna yang login, dan pemeriksaan peran."""
from typing import Annotated

from fastapi import Cookie, Depends, Header
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import User
from .services import auth
from .services.auth import ROLES
from .services.core import fail

COOKIE = "erp_session"


def get_db():
    with SessionLocal() as session:
        yield session


Db = Annotated[Session, Depends(get_db)]
Token = Annotated[str | None, Cookie(alias=COOKIE)]


def current_user(session: Db, token: Token = None) -> User:
    user = auth.user_of(session, token)
    if user is None:
        fail("Silakan login terlebih dahulu.", 401)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def allow(*roles: str):
    """Batasi endpoint untuk peran tertentu.

    Peran berasal dari akun yang login. Hanya Head Office yang boleh bertindak sebagai peran lain lewat X-Role.
    """
    def check(session: Db, user: CurrentUser, x_role: Annotated[str, Header()] = "") -> str:
        role = x_role if user.role == "ADMIN" and x_role in ROLES else user.role
        if role != "ADMIN" and role not in roles:
            fail(f"Aksi ini dikerjakan oleh {' / '.join(ROLES[r] for r in roles) or 'Head Office'}.", 403)
        session.info["role"] = role
        return role
    return Depends(check)
