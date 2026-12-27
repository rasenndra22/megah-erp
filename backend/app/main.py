"""API Megah ERP."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import select

from . import dataset
from .database import ONLINE, Base, SessionLocal, engine
from .deps import current_user
from .models import Material, User
from .routers import auth, finance, inventory, master, overview, production, purchasing, sales
from .services.auth import create_accounts


@asynccontextmanager
async def lifespan(_: FastAPI):
    if ONLINE:  # database online disiapkan sekali lewat `app.siapkan_online`
        yield
        return
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        if session.scalar(select(Material.id).limit(1)) is None:
            dataset.reset(session)
        if session.scalar(select(User.id).limit(1)) is None:
            create_accounts(session)
    yield


app = FastAPI(title="Megah ERP API", version="2.0.0", lifespan=lifespan)
app.include_router(auth.router)
for module in (overview, sales, production, purchasing, inventory, finance, master):
    app.include_router(module.router, dependencies=[Depends(current_user)])  # semua data wajib login
