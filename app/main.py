import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.fan import router as fan_router
from app.api.idols import router as idols_router
from app.api.manager import router as manager_router
from app.api.system import router as system_router
from app.core.config import PHOTOS_DIR, PROFILES_DIR, Settings
from app.db.database import initialize_database
from app.services.auth_service import ensure_manager_account


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    initialize_database()
    ensure_manager_account(settings.manager_password.get_secret_value())
    yield


logging.basicConfig(level=logging.INFO)

app = FastAPI(title="버추얼 아이돌 챗봇 API", lifespan=lifespan)
app.include_router(system_router)
app.include_router(idols_router)
app.include_router(auth_router)
app.include_router(fan_router)
app.include_router(manager_router)
app.mount("/profiles", StaticFiles(directory=PROFILES_DIR), name="profiles")
app.mount("/photos", StaticFiles(directory=PHOTOS_DIR, check_dir=False), name="photos")
