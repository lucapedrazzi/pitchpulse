from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import Base, engine
import app.models  # noqa: F401 - registra tutti i modelli ORM su Base.metadata
from app.routers.auth import router as auth_router
from app.routers.bookings import router as bookings_router
from app.routers.centers import router as centers_router
from app.routers.notifications import router as notifications_router
from app.routers.tickets import router as tickets_router
from app.routers.weather import router as weather_router
from app.routers.ws import router as ws_router

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Crea le tabelle su PostgreSQL all'avvio se non esistono ancora."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="PitchPulse API",
    description="Backend real-time per gestione campi da calcio modulari, bacheca e manutenzione",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.include_router(auth_router)
app.include_router(centers_router)
app.include_router(bookings_router)
app.include_router(notifications_router)
app.include_router(tickets_router)
app.include_router(weather_router)
app.include_router(ws_router)


@app.get("/health", tags=["system"])
def health_check():
    """Endpoint di controllo stato del servizio backend."""
    return {"status": "ok", "service": "pitchpulse-api"}
