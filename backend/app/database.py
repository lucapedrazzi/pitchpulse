from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Classe base per i modelli SQLAlchemy."""


def get_db():
    """Fornisce una sessione DB per ciascuna richiesta HTTP e la chiude al termine."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
