"""Login, logout, dan ganti kata sandi."""
from fastapi import APIRouter, Request, Response

from ..deps import COOKIE, CurrentUser, Db, Token
from ..models import User
from ..schemas import LoginIn, PasswordIn
from ..services import auth

router = APIRouter(prefix="/api", tags=["Akun"])


def view(user: User) -> dict:
    return {"username": user.username, "role": user.role}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/auth/login")
def login(body: LoginIn, s: Db, request: Request, response: Response):
    user, token = auth.login(s, body.username, body.password)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=auth.SESSION_HOURS * 3600, httponly=True, samesite="lax", secure=secure)
    return view(user)


@router.get("/auth/me")
def me(s: Db, token: Token = None):
    """Akun yang sedang login, atau null."""
    user = auth.user_of(s, token)
    return view(user) if user else None


@router.post("/auth/logout")
def logout(s: Db, response: Response, token: Token = None):
    auth.logout(s, token)
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.post("/auth/password")
def password(body: PasswordIn, s: Db, user: CurrentUser, token: Token = None):
    auth.change_password(s, user, token or "", body.old_password, body.new_password)
    return {"ok": True}
