from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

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
from app.services.exceptions import DomainError

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Crea le tabelle su PostgreSQL all'avvio se non esistono ancora."""
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS age INTEGER"))
        conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_play_time VARCHAR(50)")
        )
        conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_play_days VARCHAR(30)")
        )
        conn.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS skill_level VARCHAR(20)")
        )
        conn.execute(
            text(
                "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS skill_level VARCHAR(20) NOT NULL DEFAULT 'ANY'"
            )
        )
    if engine.dialect.name == "postgresql":
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(
                text("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'SLOT_FREED'")
            )
    if settings.auto_seed_demo:
        from app.seed import run_seed

        run_seed()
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


@app.middleware("http")
async def add_security_headers(request, call_next):
    """Aggiunge security header HTTP standard a tutte le risposte."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.include_router(auth_router)
app.include_router(centers_router)
app.include_router(bookings_router)
app.include_router(notifications_router)
app.include_router(tickets_router)
app.include_router(weather_router)
app.include_router(ws_router)


@app.exception_handler(DomainError)
async def domain_error_handler(_request, exc: DomainError):
    """Traduce le eccezioni di dominio dei Service in risposte HTTP strutturate."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health", tags=["system"])
def health_check():
    """Endpoint di controllo stato del servizio backend."""
    return {"status": "ok", "service": "pitchpulse-api"}


if (FRONTEND_DIST_DIR / "index.html").is_file():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

    _dist_root = FRONTEND_DIST_DIR.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend_spa(full_path: str):
        """Serve la build React (single-origin HTTPS su Render) mantenendo i 404 API."""
        if (
            full_path == "api"
            or full_path.startswith("api/")
            or full_path == "uploads"
            or full_path.startswith("uploads/")
            or full_path == "ws"
        ):
            raise HTTPException(status_code=404, detail="Not Found")

        if full_path:
            candidate = (FRONTEND_DIST_DIR / full_path).resolve()
            if candidate.is_relative_to(_dist_root) and candidate.is_file():
                return FileResponse(candidate)

        return FileResponse(FRONTEND_DIST_DIR / "index.html")
