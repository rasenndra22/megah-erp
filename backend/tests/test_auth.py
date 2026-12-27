"""Tes login: sesi, pembatasan peran, ganti sandi, dan perlindungan data."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.deps import COOKIE, get_db
from app.main import app
from app.services import auth


@pytest.fixture
def site(tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, autoflush=False, expire_on_commit=False)
    path = tmp_path / "akun.txt"
    with sessions() as s:
        auth.create_accounts(s, path)
    passwords = {}
    for line in path.read_text(encoding="utf-8").splitlines()[4:]:
        *_, username, password = line.split()
        passwords[username] = password

    def override():
        with sessions() as s:
            yield s

    app.dependency_overrides[get_db] = override
    yield sessions, passwords
    app.dependency_overrides.clear()
    engine.dispose()


def enter(username: str, password: str, code: int = 200, **kw) -> TestClient:
    client = TestClient(app, **kw)
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == code, response.text
    return client


def test_every_data_endpoint_needs_login(site):
    client = TestClient(app)
    public = {"/api/health", "/api/auth/login", "/api/auth/me", "/api/auth/logout"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path not in public:
                url = path.replace("{", "").replace("}", "")
                response = client.request(method, url, headers={"X-Role": "ADMIN"})
                assert response.status_code == 401, f"{method} {path}: {response.status_code}"
                checked += 1
    assert checked > 60


def test_each_role_has_its_own_account(site):
    _, passwords = site
    assert len(passwords) == len(auth.ROLES) == len(set(passwords.values()))
    roles = {enter(u, p).get("/api/auth/me").json()["role"] for u, p in passwords.items()}
    assert roles == set(auth.ROLES)


def test_role_cannot_be_faked_with_header(site):
    _, passwords = site
    client = enter("sales", passwords["sales"])
    for claimed in ("ADMIN", "FINANCE", "MANAGER"):
        assert client.post("/api/master/reset", headers={"X-Role": claimed}).status_code == 403
        price = client.post("/api/master/metal-prices", headers={"X-Role": claimed},
                            json={"kadar": "18K", "price_per_gram": 1})
        assert price.status_code == 403


def test_logout_and_expired_or_invalid_session(site):
    _, passwords = site
    client = enter("finance", passwords["finance"])
    stolen = client.cookies[COOKIE]
    assert client.get("/api/tasks").status_code == 200
    client.post("/api/auth/logout")
    assert TestClient(app, cookies={COOKIE: stolen}).get("/api/tasks").status_code == 401
    assert TestClient(app, cookies={COOKIE: "palsu"}).get("/api/tasks").status_code == 401


def test_wrong_password_is_locked_after_five_tries(site):
    _, passwords = site
    for _ in range(auth.MAX_FAILURES):
        enter("gudang", "salah", 401)
    enter("gudang", passwords["gudang"], 429)
    enter("ppic", passwords["ppic"])  # akun lain tidak ikut terkunci
    enter("tidakada", "salah", 401)


def test_change_password_signs_out_other_devices(site):
    _, passwords = site
    here, other = enter("rnd", passwords["rnd"]), enter("rnd", passwords["rnd"])
    url = "/api/auth/password"
    assert here.post(url, json={"old_password": "salah", "new_password": "sandi-baru-1"}).status_code == 422
    assert here.post(url, json={"old_password": passwords["rnd"], "new_password": "pendek"}).status_code == 422
    assert here.post(url, json={"old_password": passwords["rnd"], "new_password": "sandi-baru-1"}).status_code == 200
    assert here.get("/api/tasks").status_code == 200
    assert other.get("/api/tasks").status_code == 401
    enter("rnd", passwords["rnd"], 401)
    enter("rnd", "sandi-baru-1")


def test_cookie_flags(site):
    _, passwords = site
    body = {"username": "sales", "password": passwords["sales"]}
    local = TestClient(app).post("/api/auth/login", json=body).headers["set-cookie"].lower()
    public = TestClient(app).post("/api/auth/login", json=body, headers={"X-Forwarded-Proto": "https"}).headers["set-cookie"].lower()
    assert "httponly" in local and "samesite=lax" in local and "secure" not in local
    assert "secure" in public


def test_reload_dataset_keeps_accounts(site):
    _, passwords = site
    client = enter("headoffice", passwords["headoffice"])
    assert client.post("/api/master/reset", json={}).status_code == 200
    assert client.get("/api/auth/me").json()["role"] == "ADMIN"
    enter("sales", passwords["sales"])
