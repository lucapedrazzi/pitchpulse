from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import PartnershipStatus, PitchStatus, UserRole
from app.models.user import User
from app.schemas.weather import CenterWeatherOut, CoveredAlternativeOut
from app.security import get_optional_current_user
from app.services.weather_service import fetch_hourly_weather

router = APIRouter(prefix="/api/weather", tags=["weather"])


@router.get("/center/{center_id}", response_model=CenterWeatherOut)
async def get_center_weather(
    center_id: int,
    target_date: date | None = Query(
        default=None, description="Data previsione YYYY-MM-DD (default oggi)"
    ),
    next_24h: bool = Query(
        default=False,
        description="Se true, restituisce le previsioni dall'ora attuale fino a +24 ore",
    ),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """
    Restituisce le previsioni orarie Open-Meteo per le coordinate del centro.
    Se rileva rischio pioggia, suggerisce automaticamente campi coperti attivi a Modena.
    """
    center = db.get(Center, center_id)
    if center is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")
    if center.partnership_status != PartnershipStatus.APPROVED:
        is_staff = current_user is not None and (
            current_user.role == UserRole.PLATFORM_ADMIN
            or (current_user.role == UserRole.CENTER_MANAGER and center.manager_id == current_user.id)
        )
        if not is_staff:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")

    effective_date = target_date or datetime.now(timezone.utc).date()
    available, cached, hours = await fetch_hourly_weather(
        latitude=center.latitude,
        longitude=center.longitude,
        target_date=effective_date,
        next_24h=next_24h,
    )
    has_rain_risk = any(h["rain_risk"] for h in hours)

    covered_alternatives: list[CoveredAlternativeOut] = []
    if has_rain_risk:
        configs = (
            db.query(PitchConfig)
            .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
            .join(Center, PhysicalPitch.center_id == Center.id)
            .options(
                selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center)
            )
            .filter(
                Center.partnership_status == PartnershipStatus.APPROVED,
                PhysicalPitch.is_covered.is_(True),
                PhysicalPitch.status == PitchStatus.ACTIVE,
                PitchConfig.is_active.is_(True),
            )
            .all()
        )
        # Mostra per primi eventuali campi coperti dello stesso centro sportivo
        configs.sort(
            key=lambda c: (
                0 if c.physical_pitch.center_id == center.id else 1,
                c.price_per_hour,
            )
        )
        for cfg in configs[:6]:
            c = cfg.physical_pitch.center
            covered_alternatives.append(
                CoveredAlternativeOut(
                    center_id=c.id,
                    center_name=c.name,
                    pitch_config_id=cfg.id,
                    label=cfg.label,
                    format=cfg.format,
                    price_per_hour=cfg.price_per_hour,
                )
            )

    return CenterWeatherOut(
        center_id=center.id,
        center_name=center.name,
        target_date=effective_date,
        available=available,
        has_rain_risk=has_rain_risk,
        cached=cached,
        hours=hours,
        covered_alternatives=covered_alternatives,
    )
