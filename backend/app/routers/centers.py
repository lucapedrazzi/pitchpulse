from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.enums import UserRole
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
from app.services.center_service import CenterService

router = APIRouter(prefix="/api/centers", tags=["centers & pitches"])


# --- Lettura Centri (Mappa Cittadina, Gestore, Admin) ---


@router.get("", response_model=list[CenterOut])
def list_approved_centers(
    format: int | None = Query(default=None, description="Filtra per formato campo (5, 7, 9, 11)"),
    is_covered: bool | None = Query(default=None, description="Filtra per campi coperti/scoperti"),
    db: Session = Depends(get_db),
):
    """Restituisce i centri sportivi con collaborazione APPROVED visibili sulla mappa cittadina."""
    return CenterService(db).list_approved(pitch_format=format, is_covered=is_covered)


@router.get("/my", response_model=list[CenterOut])
def list_my_centers(
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Restituisce tutti i centri gestiti dall'utente corrente (inclusi quelli PENDING)."""
    return CenterService(db).list_by_manager(current_user)


@router.get("/admin/all", response_model=list[CenterOut])
def list_all_centers_admin(
    _: User = Depends(require_roles(UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Pannello Admin: elenca tutti i centri sportivi (PENDING, APPROVED, SUSPENDED)."""
    return CenterService(db).list_all()


@router.get("/{center_id}", response_model=CenterOut)
def get_center_detail(
    center_id: int,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """Dettaglio completo di un singolo centro sportivo (visibile solo se APPROVED, o a gestore/admin)."""
    return CenterService(db).get_detail(center_id, current_user)


# --- CRUD Centri & Flusso Collaborazione ---


@router.post("", response_model=CenterOut, status_code=status.HTTP_201_CREATED)
def create_center(
    payload: CenterCreate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Candida un nuovo centro sportivo alla rete cittadina (PENDING finché l'Admin non approva)."""
    return CenterService(db).create_center(payload, current_user)


@router.put("/{center_id}", response_model=CenterOut)
def update_center(
    center_id: int,
    payload: CenterUpdate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Aggiorna anagrafica e coordinate di un centro sportivo."""
    return CenterService(db).update_center(center_id, payload, current_user)


@router.patch("/{center_id}/partnership", response_model=CenterOut)
def update_partnership_status(
    center_id: int,
    payload: PartnershipStatusUpdate,
    _: User = Depends(require_roles(UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Solo PLATFORM_ADMIN: approva o sospende la collaborazione di un centro sportivo."""
    return CenterService(db).update_partnership_status(center_id, payload)


@router.delete("/{center_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_center(
    center_id: int,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Elimina un centro sportivo e le relative strutture associate."""
    CenterService(db).delete_center(center_id, current_user)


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
    return CenterService(db).create_pitch(center_id, payload, current_user)


@router.put("/pitches/{pitch_id}", response_model=PhysicalPitchOut)
def update_physical_pitch(
    pitch_id: int,
    payload: PhysicalPitchUpdate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Modifica caratteristiche o stato di agibilità di un terreno fisico."""
    return CenterService(db).update_pitch(pitch_id, payload, current_user)


@router.delete("/pitches/{pitch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_physical_pitch(
    pitch_id: int,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Elimina un terreno fisico e le relative configurazioni."""
    CenterService(db).delete_pitch(pitch_id, current_user)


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
    return CenterService(db).create_pitch_config(pitch_id, payload, current_user)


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
    return CenterService(db).apply_layout_preset(pitch_id, payload, current_user)


@router.put("/configs/{config_id}", response_model=PitchConfigOut)
def update_pitch_config(
    config_id: int,
    payload: PitchConfigUpdate,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Modifica tariffa, richiesta di approvazione o stato attivo di una configurazione."""
    return CenterService(db).update_pitch_config(config_id, payload, current_user)


@router.delete("/configs/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pitch_config(
    config_id: int,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Rimuove una configurazione prenotabile da un terreno."""
    CenterService(db).delete_pitch_config(config_id, current_user)
