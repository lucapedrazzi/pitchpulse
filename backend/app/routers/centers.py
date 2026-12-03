from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import PartnershipStatus, UserRole
from app.models.user import User
from app.schemas.center import (
    CenterCreate,
    CenterOut,
    CenterUpdate,
    PartnershipStatusUpdate,
    PhysicalPitchCreate,
    PhysicalPitchOut,
    PhysicalPitchUpdate,
    PitchConfigCreate,
    PitchConfigOut,
    PitchConfigUpdate,
    PitchPresetApply,
)
from app.security import get_optional_current_user, require_roles
from app.services.pitch_factory import PitchLayoutFactory

router = APIRouter(prefix="/api/centers", tags=["centers & pitches"])


def _query_centers_with_pitches(db: Session):
    """Eager loading per evitare il problema delle N+1 query su terreni e configurazioni."""
    return db.query(Center).options(
        selectinload(Center.physical_pitches).selectinload(PhysicalPitch.configs)
    )


def _ensure_center_access(center: Center, user: User) -> None:
    if user.role != UserRole.PLATFORM_ADMIN and center.manager_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non sei il gestore autorizzato di questo centro sportivo",
        )


# --- Lettura Centri (Mappa Cittadina, Gestore, Admin) ---


@router.get("", response_model=list[CenterOut])
def list_approved_centers(
    format: int | None = Query(default=None, description="Filtra per formato campo (5, 7, 9, 11)"),
    is_covered: bool | None = Query(default=None, description="Filtra per campi coperti/scoperti"),
    db: Session = Depends(get_db),
):
    """Restituisce i centri sportivi con collaborazione APPROVED visibili sulla mappa cittadina."""
    centers = (
        _query_centers_with_pitches(db)
        .filter(Center.partnership_status == PartnershipStatus.APPROVED)
        .order_by(Center.name.asc())
        .all()
    )

    if format is None and is_covered is None:
        return centers

    filtered: list[Center] = []
    for center in centers:
        matching_pitch = any(
            (is_covered is None or pitch.is_covered == is_covered)
            and (
                format is None
                or any(cfg.is_active and cfg.format == format for cfg in pitch.configs)
            )
            for pitch in center.physical_pitches
        )
        if matching_pitch:
            filtered.append(center)
    return filtered


@router.get("/my", response_model=list[CenterOut])
def list_my_centers(
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Restituisce tutti i centri gestiti dall'utente corrente (inclusi quelli PENDING)."""
    return (
        _query_centers_with_pitches(db)
        .filter(Center.manager_id == current_user.id)
        .order_by(Center.created_at.desc())
        .all()
    )


@router.get("/admin/all", response_model=list[CenterOut])
def list_all_centers_admin(
    _: User = Depends(require_roles(UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Pannello Admin: elenca tutti i centri sportivi (PENDING, APPROVED, SUSPENDED)."""
    return _query_centers_with_pitches(db).order_by(Center.created_at.desc()).all()


@router.get("/{center_id}", response_model=CenterOut)
def get_center_detail(
    center_id: int,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """Dettaglio completo di un singolo centro sportivo (visibile solo se APPROVED, o a gestore/admin)."""
    center = _query_centers_with_pitches(db).filter(Center.id == center_id).first()
    if center is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")
    if center.partnership_status != PartnershipStatus.APPROVED:
        is_owner = current_user is not None and (
            current_user.role == UserRole.PLATFORM_ADMIN or center.manager_id == current_user.id
        )
        if not is_owner:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")
    return center


# --- CRUD Centri & Flusso Collaborazione ---


@router.post("", response_model=CenterOut, status_code=status.HTTP_201_CREATED)
def create_center(
    payload: CenterCreate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Candida un nuovo centro sportivo alla rete cittadina (PENDING finché l'Admin non approva)."""
    initial_status = (
        PartnershipStatus.APPROVED
        if current_user.role == UserRole.PLATFORM_ADMIN
        else PartnershipStatus.PENDING
    )
    center = Center(
        manager_id=current_user.id,
        name=payload.name.strip(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        partnership_status=initial_status,
    )
    db.add(center)
    db.commit()
    db.refresh(center)
    return center


@router.put("/{center_id}", response_model=CenterOut)
def update_center(
    center_id: int,
    payload: CenterUpdate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Aggiorna anagrafica e coordinate di un centro sportivo."""
    center = _query_centers_with_pitches(db).filter(Center.id == center_id).first()
    if center is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")
    _ensure_center_access(center, current_user)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(center, field, value.strip() if isinstance(value, str) else value)

    db.commit()
    db.refresh(center)
    return center


@router.patch("/{center_id}/partnership", response_model=CenterOut)
def update_partnership_status(
    center_id: int,
    payload: PartnershipStatusUpdate,
    _: User = Depends(require_roles(UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Solo PLATFORM_ADMIN: approva o sospende la collaborazione di un centro sportivo."""
    center = _query_centers_with_pitches(db).filter(Center.id == center_id).first()
    if center is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")

    center.partnership_status = payload.partnership_status
    db.commit()
    db.refresh(center)
    return center


@router.delete("/{center_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_center(
    center_id: int,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Elimina un centro sportivo e le relative strutture associate."""
    center = db.get(Center, center_id)
    if center is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")
    _ensure_center_access(center, current_user)

    db.delete(center)
    db.commit()


# --- CRUD Terreni Fisici (PhysicalPitch) ---


@router.post(
    "/{center_id}/pitches",
    response_model=PhysicalPitchOut,
    status_code=status.HTTP_201_CREATED,
)
def create_physical_pitch(
    center_id: int,
    payload: PhysicalPitchCreate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Aggiunge un nuovo terreno fisico a un impianto sportivo."""
    center = db.get(Center, center_id)
    if center is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centro non trovato")
    _ensure_center_access(center, current_user)

    pitch = PhysicalPitch(
        center_id=center.id,
        name=payload.name.strip(),
        surface_type=payload.surface_type,
        is_covered=payload.is_covered,
        has_lighting=payload.has_lighting,
        status=payload.status,
    )
    db.add(pitch)
    db.commit()
    db.refresh(pitch)
    return pitch


@router.put("/pitches/{pitch_id}", response_model=PhysicalPitchOut)
def update_physical_pitch(
    pitch_id: int,
    payload: PhysicalPitchUpdate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Modifica caratteristiche o stato di agibilità di un terreno fisico."""
    pitch = (
        db.query(PhysicalPitch)
        .options(selectinload(PhysicalPitch.configs), selectinload(PhysicalPitch.center))
        .filter(PhysicalPitch.id == pitch_id)
        .first()
    )
    if pitch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terreno non trovato")
    _ensure_center_access(pitch.center, current_user)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pitch, field, value.strip() if isinstance(value, str) else value)

    db.commit()
    db.refresh(pitch)
    return pitch


@router.delete("/pitches/{pitch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_physical_pitch(
    pitch_id: int,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Elimina un terreno fisico e le relative configurazioni."""
    pitch = (
        db.query(PhysicalPitch)
        .options(selectinload(PhysicalPitch.center))
        .filter(PhysicalPitch.id == pitch_id)
        .first()
    )
    if pitch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terreno non trovato")
    _ensure_center_access(pitch.center, current_user)

    db.delete(pitch)
    db.commit()


# --- CRUD Configurazioni Prenotabili / Divisioni (PitchConfig) ---


@router.post(
    "/pitches/{pitch_id}/configs",
    response_model=PitchConfigOut,
    status_code=status.HTTP_201_CREATED,
)
def create_pitch_config(
    pitch_id: int,
    payload: PitchConfigCreate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Aggiunge una configurazione prenotabile/divisibile (es. Intero 11 o Settore 7 su richiesta)."""
    pitch = (
        db.query(PhysicalPitch)
        .options(selectinload(PhysicalPitch.center))
        .filter(PhysicalPitch.id == pitch_id)
        .first()
    )
    if pitch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terreno non trovato")
    _ensure_center_access(pitch.center, current_user)

    config = PitchConfig(
        physical_pitch_id=pitch.id,
        label=payload.label.strip(),
        format=payload.format,
        split_group=payload.split_group,
        zone_start=payload.zone_start,
        zone_end=payload.zone_end,
        requires_approval=payload.requires_approval,
        price_per_hour=payload.price_per_hour,
        is_active=payload.is_active,
    )
    db.add(config)
    db.commit()
    db.refresh(config)
    return config


@router.post(
    "/pitches/{pitch_id}/apply-preset",
    response_model=list[PitchConfigOut],
    status_code=status.HTTP_201_CREATED,
)
def apply_pitch_layout_preset(
    pitch_id: int,
    payload: PitchPresetApply,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Genera automaticamente tutte le configurazioni di un preset tramite PitchLayoutFactory."""
    pitch = (
        db.query(PhysicalPitch)
        .options(selectinload(PhysicalPitch.center), selectinload(PhysicalPitch.configs))
        .filter(PhysicalPitch.id == pitch_id)
        .first()
    )
    if pitch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terreno non trovato")
    _ensure_center_access(pitch.center, current_user)

    if any(cfg.split_group == payload.split_group for cfg in pitch.configs):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Il preset {payload.split_group.value} è già configurato su questo terreno",
        )

    created_configs = PitchLayoutFactory.build_configs(
        physical_pitch_id=pitch.id,
        pitch_name=pitch.name,
        split_group=payload.split_group,
        price_per_hour=payload.price_per_hour,
    )
    db.add_all(created_configs)
    db.commit()
    for cfg in created_configs:
        db.refresh(cfg)
    return created_configs


@router.put("/configs/{config_id}", response_model=PitchConfigOut)
def update_pitch_config(
    config_id: int,
    payload: PitchConfigUpdate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Modifica tariffa, richiesta di approvazione o stato attivo di una configurazione."""
    config = (
        db.query(PitchConfig)
        .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
        .filter(PitchConfig.id == config_id)
        .first()
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Configurazione non trovata"
        )
    _ensure_center_access(config.physical_pitch.center, current_user)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(config, field, value.strip() if isinstance(value, str) else value)

    db.commit()
    db.refresh(config)
    return config


@router.delete("/configs/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pitch_config(
    config_id: int,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Rimuove una configurazione prenotabile da un terreno."""
    config = (
        db.query(PitchConfig)
        .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
        .filter(PitchConfig.id == config_id)
        .first()
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Configurazione non trovata"
        )
    _ensure_center_access(config.physical_pitch.center, current_user)

    db.delete(config)
    db.commit()
