import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.booking import Booking
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import (
    BookingStatus,
    NotificationType,
    PartnershipStatus,
    PitchStatus,
    TicketCategory,
    TicketSeverity,
    TicketStatus,
    UserRole,
)
from app.models.maintenance import MaintenanceTicket
from app.models.user import User
from app.schemas.ticket import TicketOut, TicketUpdate
from app.security import get_current_user, get_optional_current_user
from app.services.conflict_engine import ensure_utc, is_night_slot
from app.services.notifier import create_and_push_notification
from app.services.ticket_strategies import get_ticket_impact_strategy
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/tickets", tags=["maintenance & tickets"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
COMPATIBLE_IMAGE_EXTENSIONS = {
    ".jpg": {".jpg", ".jpeg"},
    ".png": {".png"},
    ".webp": {".webp"},
}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


def detect_image_format(content: bytes) -> str | None:
    """Verifica i magic bytes reali del file caricato per JPEG, PNG e WEBP."""
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return None


def _ticket_query(db: Session):
    return db.query(MaintenanceTicket).options(
        selectinload(MaintenanceTicket.physical_pitch).selectinload(PhysicalPitch.center),
        selectinload(MaintenanceTicket.reporter),
    )


def _serialize_ticket(
    ticket: MaintenanceTicket,
    include_reporter_name: bool = True,
) -> TicketOut:
    pitch = ticket.physical_pitch
    center = pitch.center
    return TicketOut(
        id=ticket.id,
        physical_pitch_id=pitch.id,
        physical_pitch_name=pitch.name,
        center_id=center.id,
        center_name=center.name,
        reporter_id=ticket.reporter_id,
        reporter_name=ticket.reporter.full_name if include_reporter_name else "Utente registrato",
        category=ticket.category,
        severity=ticket.severity,
        status=ticket.status,
        title=ticket.title,
        description=ticket.description,
        coord_x=ticket.coord_x,
        coord_y=ticket.coord_y,
        photo_url=ticket.photo_url,
        created_at=ticket.created_at,
    )


def _is_center_staff(user: User, center_manager_id: int) -> bool:
    return user.role == UserRole.PLATFORM_ADMIN or (
        user.role == UserRole.CENTER_MANAGER and center_manager_id == user.id
    )


async def _save_upload(photo: UploadFile) -> str:
    """Valida estensione, dimensione e magic bytes dell'immagine salvandola in backend/uploads/."""
    ext = Path(photo.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato immagine non supportato (ammessi: .jpg, .jpeg, .png, .webp)",
        )
    content = await photo.read()
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Il file immagine allegato è vuoto",
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="L'immagine supera la dimensione massima consentita di 5 MB",
        )

    detected = detect_image_format(content)
    if detected is None or ext not in COMPATIBLE_IMAGE_EXTENSIONS[detected]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Il contenuto del file non corrisponde a un'immagine valida (JPEG, PNG o WEBP)",
        )

    filename = f"{uuid.uuid4().hex}{detected}"
    (UPLOAD_DIR / filename).write_bytes(content)
    return f"/uploads/{filename}"


def _delete_local_photo(photo_url: str | None) -> None:
    if not photo_url or not photo_url.startswith("/uploads/"):
        return
    filename = photo_url.removeprefix("/uploads/")
    candidate = (UPLOAD_DIR / filename).resolve()
    if candidate.parent == UPLOAD_DIR.resolve() and candidate.is_file():
        candidate.unlink(missing_ok=True)


async def _sync_pitch_status_and_impact(
    db: Session,
    pitch: PhysicalPitch,
    trigger_ticket: MaintenanceTicket | None = None,
) -> None:
    """
    Ricalcola lo stato del terreno fisico dai ticket attivi e propaga eventuali blocchi
    alle prenotazioni confermate future (totale, solo serale o solo settore SVG colpito).
    """
    # Acquisisce lock esclusivo sul terreno fisico per sincronizzare stato e blocchi prenotazioni
    # con eventuali create_booking o decide_split_request concorrenti
    pitch = (
        db.query(PhysicalPitch)
        .filter(PhysicalPitch.id == pitch.id)
        .populate_existing()
        .with_for_update()
        .one()
    )

    active_tickets = (
        db.query(MaintenanceTicket)
        .filter(
            MaintenanceTicket.physical_pitch_id == pitch.id,
            MaintenanceTicket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS]),
        )
        .all()
    )

    if any(t.severity == TicketSeverity.TOTAL_BLOCK for t in active_tickets):
        pitch.status = PitchStatus.MAINTENANCE
    elif any(t.severity == TicketSeverity.NIGHT_BLOCK for t in active_tickets):
        pitch.status = PitchStatus.LIGHTING_FAULT
    else:
        pitch.status = PitchStatus.ACTIVE

    affected_organizers: list[tuple[int, str, str]] = []
    if (
        trigger_ticket is not None
        and trigger_ticket.status in (TicketStatus.OPEN, TicketStatus.IN_PROGRESS)
        and trigger_ticket.severity
        in (TicketSeverity.TOTAL_BLOCK, TicketSeverity.NIGHT_BLOCK, TicketSeverity.SECTOR_BLOCK)
    ):
        now_utc = datetime.now(timezone.utc)
        confirmed_bookings = (
            db.query(Booking)
            .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
            .options(selectinload(Booking.pitch_config))
            .filter(
                PitchConfig.physical_pitch_id == pitch.id,
                Booking.status == BookingStatus.CONFIRMED,
                Booking.end_time >= now_utc,
            )
            .all()
        )
        strategy = get_ticket_impact_strategy(trigger_ticket.severity)
        for booking in confirmed_bookings:
            cfg = booking.pitch_config
            is_impacted, _ = strategy.affects_slot(
                trigger_ticket,
                cfg,
                is_night=is_night_slot(booking.start_time, booking.end_time),
            )

            if is_impacted:
                booking.status = BookingStatus.MAINT_BLOCKED
                booking.open_lobby = False
                slot_str = ensure_utc(booking.start_time).strftime("%d/%m %H:%M")
                affected_organizers.append((booking.organizer_id, cfg.label, slot_str))

    db.commit()

    for organizer_id, cfg_label, slot_str in affected_organizers:
        await create_and_push_notification(
            db=db,
            user_id=organizer_id,
            notif_type=NotificationType.PITCH_MAINTENANCE,
            message=(
                f"Attenzione: prenotazione '{cfg_label}' ({slot_str} UTC) sospesa per guasto "
                f"su {pitch.name} ({trigger_ticket.title})."
            ),
        )

    await ws_manager.broadcast(
        "PITCH_STATUS_CHANGED",
        {
            "center_id": pitch.center_id,
            "physical_pitch_id": pitch.id,
            "status": pitch.status.value,
        },
    )
    await ws_manager.broadcast(
        "SLOT_UPDATED",
        {
            "center_id": pitch.center_id,
            "physical_pitch_id": pitch.id,
        },
    )


@router.get("", response_model=list[TicketOut])
def list_tickets(
    center_id: int | None = Query(default=None),
    physical_pitch_id: int | None = Query(default=None),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    severity: TicketSeverity | None = Query(default=None),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """Elenca i ticket di manutenzione filtrabili per centro, campo, stato o gravità."""
    query = (
        _ticket_query(db)
        .join(PhysicalPitch, MaintenanceTicket.physical_pitch_id == PhysicalPitch.id)
        .join(Center, PhysicalPitch.center_id == Center.id)
    )
    if current_user is None or current_user.role == UserRole.PLAYER:
        query = query.filter(Center.partnership_status == PartnershipStatus.APPROVED)
    elif current_user.role == UserRole.CENTER_MANAGER:
        query = query.filter(
            or_(
                Center.partnership_status == PartnershipStatus.APPROVED,
                Center.manager_id == current_user.id,
            )
        )

    if center_id is not None:
        query = query.filter(PhysicalPitch.center_id == center_id)
    if physical_pitch_id is not None:
        query = query.filter(MaintenanceTicket.physical_pitch_id == physical_pitch_id)
    if status_filter is not None:
        query = query.filter(MaintenanceTicket.status == status_filter)
    if severity is not None:
        query = query.filter(MaintenanceTicket.severity == severity)

    tickets = query.order_by(MaintenanceTicket.created_at.desc()).all()
    return [_serialize_ticket(t, include_reporter_name=(current_user is not None)) for t in tickets]


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket_detail(
    ticket_id: int,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    """Dettaglio completo di una singola segnalazione guasto."""
    ticket = _ticket_query(db).filter(MaintenanceTicket.id == ticket_id).first()
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket non trovato")

    center = ticket.physical_pitch.center
    if center.partnership_status != PartnershipStatus.APPROVED:
        is_allowed = current_user is not None and (
            current_user.role == UserRole.PLATFORM_ADMIN
            or (current_user.role == UserRole.CENTER_MANAGER and center.manager_id == current_user.id)
        )
        if not is_allowed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket non trovato")

    return _serialize_ticket(ticket, include_reporter_name=(current_user is not None))


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    physical_pitch_id: int = Form(...),
    category: TicketCategory = Form(...),
    title: str = Form(..., min_length=3, max_length=150),
    description: str = Form(..., min_length=5, max_length=1000),
    coord_x: float = Form(..., ge=0.0, le=100.0),
    coord_y: float = Form(..., ge=0.0, le=100.0),
    severity: TicketSeverity = Form(TicketSeverity.LOW),
    photo: UploadFile | None = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Apre una segnalazione guasto con coordinate percentuali SVG [0..100] e foto opzionale.
    Solo lo staff dell'impianto può applicare subito una gravità bloccante; i giocatori
    aprono sempre con gravità LOW in attesa di verifica tecnica.
    """
    clean_title = title.strip()
    clean_description = description.strip()
    if len(clean_title) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Il titolo deve contenere almeno 3 caratteri validi",
        )
    if len(clean_description) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La descrizione deve contenere almeno 5 caratteri validi",
        )

    pitch = (
        db.query(PhysicalPitch)
        .options(selectinload(PhysicalPitch.center))
        .filter(PhysicalPitch.id == physical_pitch_id)
        .first()
    )
    if pitch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terreno non trovato")

    is_staff = _is_center_staff(current_user, pitch.center.manager_id)
    if pitch.center.partnership_status != PartnershipStatus.APPROVED and not is_staff:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terreno non trovato")
    effective_severity = severity if is_staff else TicketSeverity.LOW

    photo_url = await _save_upload(photo) if photo is not None and photo.filename else None

    ticket = MaintenanceTicket(
        physical_pitch_id=pitch.id,
        reporter_id=current_user.id,
        category=category,
        severity=effective_severity,
        status=TicketStatus.OPEN,
        title=clean_title,
        description=clean_description,
        coord_x=coord_x,
        coord_y=coord_y,
        photo_url=photo_url,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    if current_user.id != pitch.center.manager_id:
        await create_and_push_notification(
            db=db,
            user_id=pitch.center.manager_id,
            notif_type=NotificationType.PITCH_MAINTENANCE,
            message=f"Nuovo guasto segnalato su {pitch.name}: {ticket.title}",
        )

    await _sync_pitch_status_and_impact(db, pitch, trigger_ticket=ticket)

    loaded = _ticket_query(db).filter(MaintenanceTicket.id == ticket.id).one()
    return _serialize_ticket(loaded)


@router.put("/{ticket_id}", response_model=TicketOut)
async def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggiorna ticket guasto: il gestore può cambiare gravità/stato e propagare i blocchi."""
    ticket = _ticket_query(db).filter(MaintenanceTicket.id == ticket_id).first()
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket non trovato")

    pitch = ticket.physical_pitch
    is_staff = _is_center_staff(current_user, pitch.center.manager_id)
    is_reporter = ticket.reporter_id == current_user.id

    if not is_staff and not is_reporter:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non hai i permessi per modificare questo ticket",
        )

    updates = payload.model_dump(exclude_unset=True)
    if not is_staff:
        if ticket.status != TicketStatus.OPEN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non puoi modificare un ticket già preso in carico o risolto",
            )
        if "severity" in updates or "status" in updates:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo il gestore impianto può cambiare gravità o stato del guasto",
            )

    for field, value in updates.items():
        if value is not None:
            setattr(ticket, field, value.strip() if isinstance(value, str) else value)

    db.commit()
    await _sync_pitch_status_and_impact(db, pitch, trigger_ticket=ticket)

    loaded = _ticket_query(db).filter(MaintenanceTicket.id == ticket.id).one()
    return _serialize_ticket(loaded)


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Elimina un ticket (solo staff o autore se ancora OPEN) e ricalcola l'agibilità."""
    ticket = _ticket_query(db).filter(MaintenanceTicket.id == ticket_id).first()
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket non trovato")

    pitch = ticket.physical_pitch
    is_staff = _is_center_staff(current_user, pitch.center.manager_id)
    can_reporter_delete = (
        ticket.reporter_id == current_user.id and ticket.status == TicketStatus.OPEN
    )

    if not is_staff and not can_reporter_delete:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non puoi eliminare questo ticket",
        )

    photo_url = ticket.photo_url
    db.delete(ticket)
    db.commit()
    _delete_local_photo(photo_url)

    await _sync_pitch_status_and_impact(db, pitch, trigger_ticket=None)
