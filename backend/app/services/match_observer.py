"""Implementazione del Design Pattern Observer per gli annunci 'Manca il Decimo'."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enums import NeededPosition, NotificationType, PlayerPosition, UserRole
from app.models.user import User
from app.services.notifier import create_and_push_notification
from app.services.ws_manager import ws_manager

POSITION_LABELS = {
    NeededPosition.PORTIERE: "Portiere",
    NeededPosition.DIFENSORE: "Difensore",
    NeededPosition.CENTROCAMPISTA: "Centrocampista",
    NeededPosition.ATTACCANTE: "Attaccante",
}


@dataclass(frozen=True)
class LobbyOpenedEvent:
    """Evento emesso quando una partita confermata cerca giocatori in città."""

    booking_id: int
    organizer_id: int
    center_name: str
    center_city: str
    pitch_label: str
    pitch_format: int
    start_time: datetime
    missing_players: int
    needed_position: NeededPosition
    already_participant_ids: set[int] = field(default_factory=set)


class MatchObserver(ABC):
    """Interfaccia astratta (Observer) per reagire agli eventi della bacheca partite."""

    @abstractmethod
    async def update(self, event: LobbyOpenedEvent, db: Session) -> None:
        """Elabora la notifica di apertura/aggiornamento di una partita aperta."""


class RoleMatchNotificationObserver(MatchObserver):
    """
    Observer concreto: trova i giocatori iscritti nella stessa città con ruolo preferito
    compatibile (o JOLLY) e invia loro la notifica persistente + WebSocket + Telegram.
    """

    async def update(self, event: LobbyOpenedEvent, db: Session) -> None:
        query = db.query(User).filter(
            User.id != event.organizer_id,
            User.role == UserRole.PLAYER,
            func.lower(User.city) == event.center_city.lower(),
            User.notify_open_matches.is_(True),
        )
        if event.needed_position != NeededPosition.ANY:
            matching_positions = [
                PlayerPosition(event.needed_position.value),
                PlayerPosition.JOLLY,
            ]
            query = query.filter(User.preferred_position.in_(matching_positions))

        candidates = query.all()
        slot_label = event.start_time.strftime("%d/%m %H:%M")
        role_label = POSITION_LABELS.get(event.needed_position)
        role_hint = f" ({role_label})" if role_label else ""

        message = (
            f"Manca il decimo giocatore{role_hint} al {event.center_name} — "
            f"{event.pitch_label} ({slot_label} UTC)!"
        )

        for target in candidates:
            if target.id in event.already_participant_ids:
                continue
            await create_and_push_notification(
                db=db,
                user_id=target.id,
                notif_type=NotificationType.MATCH_ROLE_ALERT,
                message=message,
            )


class LobbyBroadcastObserver(MatchObserver):
    """Observer concreto: aggiorna in tempo reale la bacheca cittadina di tutti i browser."""

    async def update(self, event: LobbyOpenedEvent, db: Session) -> None:
        await ws_manager.broadcast(
            "LOBBY_UPDATED",
            {
                "booking_id": event.booking_id,
                "needed_position": event.needed_position.value,
            },
        )


class MatchEventPublisher:
    """Subject (Publisher) del pattern Observer: gestisce gli observer iscritti e li notifica."""

    def __init__(self) -> None:
        self._observers: list[MatchObserver] = []

    def attach(self, observer: MatchObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: MatchObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    async def notify(self, event: LobbyOpenedEvent, db: Session) -> None:
        for observer in list(self._observers):
            await observer.update(event, db)


match_event_publisher = MatchEventPublisher()
match_event_publisher.attach(RoleMatchNotificationObserver())
match_event_publisher.attach(LobbyBroadcastObserver())
