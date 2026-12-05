from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.enums import NeededPosition, UserRole
from app.models.user import User
from app.schemas.booking import (
    BookingCreate,
    BookingOut,
    BookingUpdate,
    LobbyJoinRequest,
    PitchConfigAvailabilityOut,
    SlotAlertCreate,
    SlotAlertOut,
    SplitDecision,
)
from app.security import get_current_user, require_roles
from app.services.booking_service import BookingService

router = APIRouter(prefix="/api/bookings", tags=["bookings & lobby"])


# --- Rotte statiche (dichiarate prima delle rotte parametriche /{booking_id}) ---


@router.get("/availability", response_model=list[PitchConfigAvailabilityOut])
def get_center_availability(
    center_id: int = Query(..., description="ID del centro sportivo"),
    target_date: date = Query(..., description="Giorno YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    """Restituisce la griglia oraria per ogni configurazione attiva del centro nella data scelta."""
    return BookingService(db).get_center_availability(center_id=center_id, target_date=target_date)


@router.get("/lobby", response_model=list[BookingOut])
def list_open_lobby_matches(
    format: int | None = Query(default=None, description="Filtra per formato (5, 7, 9, 11)"),
    center_id: int | None = Query(default=None, description="Filtra per centro sportivo"),
    needed_position: NeededPosition | None = Query(
        default=None, description="Filtra per ruolo cercato"
    ),
    skill_level: str | None = Query(
        default=None, description="Filtra per livello (PRINCIPIANTE, INTERMEDIO, COMPETITIVO)"
    ),
    db: Session = Depends(get_db),
):
    """Bacheca 'Manca il Decimo': partite confermate con posti ancora disponibili."""
    return BookingService(db).list_open_lobbies(
        pitch_format=format,
        center_id=center_id,
        needed_position=needed_position,
        skill_level=skill_level,
    )


@router.get("/alerts", response_model=list[SlotAlertOut])
def list_my_slot_alerts(
    center_id: int | None = Query(default=None, description="Filtra per centro sportivo"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Elenca gli avvisi attivi 'Avvisami se si libera' dell'utente autenticato."""
    return BookingService(db).list_my_slot_alerts(current_user, center_id=center_id)


@router.post("/alerts", response_model=SlotAlertOut, status_code=status.HTTP_201_CREATED)
def create_slot_alert(
    payload: SlotAlertCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Attiva un avviso sullo slot occupato (notifica automatica quando viene liberato)."""
    return BookingService(db).create_slot_alert(payload, current_user)


@router.delete("/alerts/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_slot_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Disattiva un avviso 'Avvisami se si libera' dell'utente."""
    BookingService(db).delete_slot_alert(alert_id, current_user)


@router.get("/my", response_model=list[BookingOut])
def list_my_bookings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Prenotazioni organizzate dall'utente o a cui partecipa tramite bacheca."""
    return BookingService(db).list_my_bookings(current_user)


@router.get("/pending-splits", response_model=list[BookingOut])
def list_pending_split_requests(
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Coda approvazioni per il Gestore: richieste di divisione campo in stato PENDING_APPROVAL."""
    return BookingService(db).list_pending_splits(current_user)


# --- Creazione, Approvazione Divisione, Aggiornamento & Cancellazione ---


@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
async def create_booking(
    payload: BookingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Crea una prenotazione (o richiesta di divisione campo) verificando conflitti con lock SQL."""
    return await BookingService(db).create_booking(payload, current_user)


@router.patch("/{booking_id}/decision", response_model=BookingOut)
async def decide_split_request(
    booking_id: int,
    payload: SplitDecision,
    current_user: User = Depends(require_roles(UserRole.CENTER_MANAGER, UserRole.PLATFORM_ADMIN)),
    db: Session = Depends(get_db),
):
    """Il Gestore del Centro approva o rifiuta una richiesta di divisione campo su disponibilità."""
    return await BookingService(db).decide_split_request(booking_id, payload, current_user)


@router.put("/{booking_id}", response_model=BookingOut)
async def update_booking(
    booking_id: int,
    payload: BookingUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permette all'organizzatore di aprire/modificare la bacheca 'Manca il Decimo' e le note."""
    return await BookingService(db).update_booking(booking_id, payload, current_user)


@router.delete("/{booking_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Annulla una prenotazione liberando lo slot e aggiornando i client via WebSocket."""
    await BookingService(db).cancel_booking(booking_id, current_user)


# --- Adesione e Uscita dalla Bacheca "Manca il Decimo" ---


@router.post("/{booking_id}/join", response_model=BookingOut)
async def join_lobby_match(
    booking_id: int,
    payload: LobbyJoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Unisce un giocatore a una partita aperta, decrementa i posti e notifica il capitano."""
    return await BookingService(db).join_lobby_match(booking_id, payload, current_user)


@router.delete("/{booking_id}/leave", response_model=BookingOut)
async def leave_lobby_match(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rimuove un giocatore dalla partita e riapre automaticamente il posto in bacheca."""
    return await BookingService(db).leave_lobby_match(booking_id, current_user)
