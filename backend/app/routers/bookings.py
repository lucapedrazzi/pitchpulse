from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.booking import Booking, LobbyParticipant
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import (
    BookingStatus,
    NeededPosition,
    NotificationType,
    PartnershipStatus,
    UserRole,
)
from app.models.user import User
from app.schemas.booking import (
    BookingCreate,
    BookingOut,
    BookingUpdate,
    LobbyJoinRequest,
    LobbyParticipantOut,
    PitchConfigAvailabilityOut,
    SplitDecision,
)
from app.security import get_current_user, require_roles
from app.services.conflict_engine import (
    check_pitch_config_availability,
    get_day_availability_for_center,
)
from app.services.match_observer import LobbyOpenedEvent, match_event_publisher
from app.services.notifier import create_and_push_notification
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/bookings", tags=["bookings & lobby"])


def _booking_query(db: Session):
    """Carica prenotazioni con relazioni annidate per evitare query N+1 in serializzazione."""
    return db.query(Booking).options(
        selectinload(Booking.pitch_config)
        .selectinload(PitchConfig.physical_pitch)
        .selectinload(PhysicalPitch.center),
        selectinload(Booking.organizer),
        selectinload(Booking.participants).selectinload(LobbyParticipant.user),
    )


def _serialize_booking(booking: Booking) -> BookingOut:
    cfg = booking.pitch_config
    pitch = cfg.physical_pitch
    center = pitch.center
    return BookingOut(
        id=booking.id,
        pitch_config_id=cfg.id,
        pitch_config_label=cfg.label,
        pitch_format=cfg.format,
        split_group=cfg.split_group,
        physical_pitch_id=pitch.id,
        physical_pitch_name=pitch.name,
        center_id=center.id,
        center_name=center.name,
        organizer_id=booking.organizer_id,
        organizer_name=booking.organizer.full_name,
        start_time=booking.start_time,
        end_time=booking.end_time,
        status=booking.status,
        open_lobby=booking.open_lobby,
        missing_players=booking.missing_players,
        needed_position=booking.needed_position,
        needed_roles=booking.needed_roles,
        price_per_player=booking.price_per_player,
        notes=booking.notes,
        created_at=booking.created_at,
        participants=[
            LobbyParticipantOut(
                id=p.id,
                user_id=p.user_id,
                user_name=p.user.full_name,
                chosen_role=p.chosen_role,
                joined_at=p.joined_at,
            )
            for p in booking.participants
        ],
    )


def _build_lobby_event(booking: Booking) -> LobbyOpenedEvent:
    cfg = booking.pitch_config
    pitch = cfg.physical_pitch
    center = pitch.center
    return LobbyOpenedEvent(
        booking_id=booking.id,
        organizer_id=booking.organizer_id,
        center_name=center.name,
        center_city=center.city,
        pitch_label=cfg.label,
        pitch_format=cfg.format,
        start_time=booking.start_time,
        missing_players=booking.missing_players,
        needed_position=booking.needed_position,
        already_participant_ids={p.user_id for p in booking.participants},
    )


# --- Rotte statiche (dichiarate prima delle rotte parametriche /{booking_id}) ---


@router.get("/availability", response_model=list[PitchConfigAvailabilityOut])
def get_center_availability(
    center_id: int = Query(..., description="ID del centro sportivo"),
    target_date: date = Query(..., description="Giorno YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    """Restituisce la griglia oraria per ogni configurazione attiva del centro nella data scelta."""
    center = db.get(Center, center_id)
    if center is None or center.partnership_status != PartnershipStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Centro sportivo non trovato o non ancora approvato",
        )
    return get_day_availability_for_center(db, center_id=center_id, target_date=target_date)


@router.get("/lobby", response_model=list[BookingOut])
def list_open_lobby_matches(
    format: int | None = Query(default=None, description="Filtra per formato (5, 7, 9, 11)"),
    center_id: int | None = Query(default=None, description="Filtra per centro sportivo"),
    needed_position: NeededPosition | None = Query(
        default=None, description="Filtra per ruolo cercato"
    ),
    db: Session = Depends(get_db),
):
    """Bacheca 'Manca il Decimo': partite confermate con posti ancora disponibili."""
    now_utc = datetime.now(timezone.utc)
    query = (
        _booking_query(db)
        .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
        .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
        .filter(
            Booking.status == BookingStatus.CONFIRMED,
            Booking.open_lobby.is_(True),
            Booking.missing_players > 0,
            Booking.end_time >= now_utc,
        )
    )
    if format is not None:
        query = query.filter(PitchConfig.format == format)
    if center_id is not None:
        query = query.filter(PhysicalPitch.center_id == center_id)
    if needed_position is not None:
        query = query.filter(Booking.needed_position == needed_position)

    bookings = query.order_by(Booking.start_time.asc()).all()
    return [_serialize_booking(b) for b in bookings]


@router.get("/my", response_model=list[BookingOut])
def list_my_bookings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Prenotazioni organizzate dall'utente o a cui partecipa tramite bacheca."""
    bookings = (
        _booking_query(db)
        .outerjoin(LobbyParticipant, LobbyParticipant.booking_id == Booking.id)
        .filter(
            or_(
                Booking.organizer_id == current_user.id,
                LobbyParticipant.user_id == current_user.id,
            )
        )
        .distinct()
        .order_by(Booking.start_time.desc())
        .all()
    )
    return [_serialize_booking(b) for b in bookings]


@router.get("/pending-splits", response_model=list[BookingOut])
def list_pending_split_requests(
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Coda approvazioni per il Gestore: richieste di divisione campo in stato PENDING_APPROVAL."""
    query = (
        _booking_query(db)
        .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
        .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
        .join(Center, PhysicalPitch.center_id == Center.id)
        .filter(Booking.status == BookingStatus.PENDING_APPROVAL)
    )
    if current_user.role != UserRole.PLATFORM_ADMIN:
        query = query.filter(Center.manager_id == current_user.id)

    bookings = query.order_by(Booking.start_time.asc()).all()
    return [_serialize_booking(b) for b in bookings]


# --- Creazione, Approvazione Divisione, Aggiornamento & Cancellazione ---


@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
async def create_booking(
    payload: BookingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Crea una prenotazione (o richiesta di divisione campo) verificando conflitti con lock SQL."""
    config = (
        db.query(PitchConfig)
        .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
        .filter(PitchConfig.id == payload.pitch_config_id)
        .first()
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Configurazione campo non trovata",
        )

    is_available, reason = check_pitch_config_availability(
        db=db,
        config=config,
        start_time=payload.start_time,
        end_time=payload.end_time,
        lock_pitch=True,
    )
    if not is_available:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=reason)

    initial_status = (
        BookingStatus.PENDING_APPROVAL if config.requires_approval else BookingStatus.CONFIRMED
    )
    booking = Booking(
        pitch_config_id=config.id,
        organizer_id=current_user.id,
        start_time=payload.start_time,
        end_time=payload.end_time,
        status=initial_status,
        open_lobby=payload.open_lobby,
        missing_players=payload.missing_players if payload.open_lobby else 0,
        needed_position=payload.needed_position,
        needed_roles=payload.needed_roles.strip() if payload.needed_roles else None,
        price_per_player=payload.price_per_player,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)

    center = config.physical_pitch.center
    if initial_status == BookingStatus.PENDING_APPROVAL:
        slot_label = payload.start_time.strftime("%d/%m %H:%M")
        await create_and_push_notification(
            db=db,
            user_id=center.manager_id,
            notif_type=NotificationType.SPLIT_REQUESTED,
            message=f"{current_user.full_name} ha richiesto la divisione '{config.label}' ({slot_label} UTC).",
        )

    await ws_manager.broadcast(
        "SLOT_UPDATED",
        {
            "center_id": center.id,
            "pitch_config_id": config.id,
            "booking_id": booking.id,
        },
    )
    loaded = _booking_query(db).filter(Booking.id == booking.id).one()
    if booking.open_lobby and booking.status == BookingStatus.CONFIRMED:
        await match_event_publisher.notify(_build_lobby_event(loaded), db)

    return _serialize_booking(loaded)


@router.patch("/{booking_id}/decision", response_model=BookingOut)
async def decide_split_request(
    booking_id: int,
    payload: SplitDecision,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Il Gestore del Centro approva o rifiuta una richiesta di divisione campo su disponibilità."""
    booking = _booking_query(db).filter(Booking.id == booking_id).first()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prenotazione non trovata")

    config = booking.pitch_config
    center = config.physical_pitch.center
    if current_user.role != UserRole.PLATFORM_ADMIN and center.manager_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non sei il gestore di questo impianto",
        )
    if booking.status != BookingStatus.PENDING_APPROVAL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Questa prenotazione non è in attesa di approvazione",
        )

    slot_label = booking.start_time.strftime("%d/%m %H:%M")
    if payload.approve:
        is_available, reason = check_pitch_config_availability(
            db=db,
            config=config,
            start_time=booking.start_time,
            end_time=booking.end_time,
            exclude_booking_id=booking.id,
            lock_pitch=True,
        )
        if not is_available:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=reason)

        booking.status = BookingStatus.CONFIRMED
        notif_type = NotificationType.SPLIT_APPROVED
        notif_msg = f"Divisione approvata per '{config.label}' ({slot_label} UTC) al {center.name}!"
    else:
        booking.status = BookingStatus.REJECTED
        booking.open_lobby = False
        notif_type = NotificationType.SPLIT_REJECTED
        reason_suffix = f" Motivo: {payload.manager_note.strip()}" if payload.manager_note else ""
        notif_msg = (
            f"Richiesta divisione '{config.label}' ({slot_label} UTC) non disponibile.{reason_suffix}"
        )

    db.commit()
    await create_and_push_notification(
        db=db,
        user_id=booking.organizer_id,
        notif_type=notif_type,
        message=notif_msg,
    )

    await ws_manager.broadcast(
        "SLOT_UPDATED",
        {
            "center_id": center.id,
            "pitch_config_id": config.id,
            "booking_id": booking.id,
        },
    )
    loaded = _booking_query(db).filter(Booking.id == booking.id).one()
    if booking.open_lobby and booking.status == BookingStatus.CONFIRMED:
        await match_event_publisher.notify(_build_lobby_event(loaded), db)

    return _serialize_booking(loaded)


@router.put("/{booking_id}", response_model=BookingOut)
async def update_booking(
    booking_id: int,
    payload: BookingUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permette all'organizzatore di aprire/modificare la bacheca 'Manca il Decimo' e le note."""
    booking = _booking_query(db).filter(Booking.id == booking_id).first()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prenotazione non trovata")
    if booking.organizer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo l'organizzatore può modificare questa prenotazione",
        )
    if booking.status in (BookingStatus.CANCELLED, BookingStatus.REJECTED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Impossibile modificare una prenotazione annullata o rifiutata",
        )

    prev_open_lobby = booking.open_lobby
    prev_needed_position = booking.needed_position

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(booking, field, value.strip() if isinstance(value, str) else value)

    if booking.open_lobby and booking.missing_players < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Indica almeno 1 giocatore mancante per mantenere aperta la bacheca",
        )

    db.commit()
    loaded = _booking_query(db).filter(Booking.id == booking.id).one()
    if (
        loaded.status == BookingStatus.CONFIRMED
        and loaded.open_lobby
        and (not prev_open_lobby or loaded.needed_position != prev_needed_position)
    ):
        await match_event_publisher.notify(_build_lobby_event(loaded), db)
    else:
        await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})

    return _serialize_booking(loaded)


@router.delete("/{booking_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Annulla una prenotazione liberando lo slot e aggiornando i client via WebSocket."""
    booking = _booking_query(db).filter(Booking.id == booking_id).first()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prenotazione non trovata")

    center = booking.pitch_config.physical_pitch.center
    is_manager = (
        current_user.role == UserRole.CENTER_MANAGER and center.manager_id == current_user.id
    )
    if (
        booking.organizer_id != current_user.id
        and not is_manager
        and current_user.role != UserRole.PLATFORM_ADMIN
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non hai i permessi per annullare questa prenotazione",
        )

    booking.status = BookingStatus.CANCELLED
    booking.open_lobby = False
    db.commit()

    await ws_manager.broadcast(
        "SLOT_UPDATED",
        {
            "center_id": center.id,
            "pitch_config_id": booking.pitch_config_id,
            "booking_id": booking.id,
        },
    )
    await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})


# --- Adesione e Uscita dalla Bacheca "Manca il Decimo" ---


@router.post("/{booking_id}/join", response_model=BookingOut)
async def join_lobby_match(
    booking_id: int,
    payload: LobbyJoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Unisce un giocatore a una partita aperta, decrementa i posti e notifica il capitano."""
    booking = (
        db.query(Booking)
        .filter(Booking.id == booking_id)
        .with_for_update()
        .first()
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partita non trovata")
    if booking.status != BookingStatus.CONFIRMED or not booking.open_lobby or booking.missing_players < 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La bacheca per questa partita è chiusa o al completo",
        )
    if booking.organizer_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sei già l'organizzatore di questa partita",
        )

    already_joined = (
        db.query(LobbyParticipant)
        .filter(
            LobbyParticipant.booking_id == booking.id,
            LobbyParticipant.user_id == current_user.id,
        )
        .first()
    )
    if already_joined is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Partecipi già a questa partita",
        )

    participant = LobbyParticipant(
        booking_id=booking.id,
        user_id=current_user.id,
        chosen_role=payload.chosen_role.strip(),
    )
    db.add(participant)
    booking.missing_players -= 1
    if booking.missing_players == 0:
        booking.open_lobby = False
    db.commit()

    remaining_text = (
        "Squadra ora al completo!"
        if booking.missing_players == 0
        else f"Mancano ancora {booking.missing_players} giocatori."
    )
    await create_and_push_notification(
        db=db,
        user_id=booking.organizer_id,
        notif_type=NotificationType.PLAYER_JOINED,
        message=f"{current_user.full_name} si è unito come {participant.chosen_role}! {remaining_text}",
    )
    await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})

    loaded = _booking_query(db).filter(Booking.id == booking.id).one()
    return _serialize_booking(loaded)


@router.delete("/{booking_id}/leave", response_model=BookingOut)
async def leave_lobby_match(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rimuove un giocatore dalla partita e riapre automaticamente il posto in bacheca."""
    booking = (
        db.query(Booking)
        .filter(Booking.id == booking_id)
        .with_for_update()
        .first()
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partita non trovata")

    participant = (
        db.query(LobbyParticipant)
        .filter(
            LobbyParticipant.booking_id == booking.id,
            LobbyParticipant.user_id == current_user.id,
        )
        .first()
    )
    if participant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Non risulti iscritto a questa partita",
        )

    prev_open_lobby = booking.open_lobby
    db.delete(participant)
    booking.missing_players += 1
    if booking.status == BookingStatus.CONFIRMED:
        booking.open_lobby = True
    db.commit()

    loaded = _booking_query(db).filter(Booking.id == booking.id).one()
    if not prev_open_lobby and loaded.open_lobby and loaded.status == BookingStatus.CONFIRMED:
        await match_event_publisher.notify(_build_lobby_event(loaded), db)
    else:
        await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})

    return _serialize_booking(loaded)
