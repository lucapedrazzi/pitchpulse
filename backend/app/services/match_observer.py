"""Implementazione del Design Pattern Observer per gli annunci 'Manca il Decimo'."""

from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.models.booking import SlotAlert
from app.models.center import PitchConfig
from app.models.enums import NeededPosition, NotificationType, PlayerPosition, UserRole
from app.models.user import User
from app.services.conflict_engine import check_pitch_config_availability, ensure_utc
from app.services.notifier import create_and_push_notifications_batch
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
        slot_label = ensure_utc(event.start_time).strftime("%d/%m %H:%M")
        role_label = POSITION_LABELS.get(event.needed_position)
        role_hint = f" ({role_label})" if role_label else ""

        message = (
            f"Manca il decimo giocatore{role_hint} al {event.center_name} — "
            f"{event.pitch_label} ({slot_label} UTC)!"
        )

        eligible_targets = [
            target for target in candidates if target.id not in event.already_participant_ids
        ]
        await create_and_push_notifications_batch(
            db=db,
            recipients=eligible_targets,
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


# --- Observer per Avvisi "Avvisami se si libera" sugli slot occupati ---


@dataclass(frozen=True)
class SlotFreedEvent:
    """Evento emesso quando una prenotazione viene annullata liberando un terreno fisico."""

    booking_id: int
    cancelled_by_user_id: int
    physical_pitch_id: int
    center_id: int
    center_name: str
    start_time: datetime
    end_time: datetime


class SlotObserver(ABC):
    """Interfaccia Observer per reagire alla liberazione di uno slot su un terreno fisico."""

    @abstractmethod
    async def update(self, event: SlotFreedEvent, db: Session) -> None:
        """Elabora la liberazione dello slot notificando eventuali giocatori in lista d'attesa."""


class SlotFreedNotificationObserver(SlotObserver):
    """
    Observer concreto: individua gli avvisi SlotAlert attivi compatibili sullo stesso terreno
    fisico, verifica che la configurazione sia effettivamente tornata libera e notifica i giocatori
    tramite WebSocket + Telegram (NotificationDispatcher).
    """

    async def update(self, event: SlotFreedEvent, db: Session) -> None:
        now_utc = datetime.now(timezone.utc)
        start_utc = ensure_utc(event.start_time)
        end_utc = ensure_utc(event.end_time)

        alerts = (
            db.query(SlotAlert)
            .join(PitchConfig, SlotAlert.pitch_config_id == PitchConfig.id)
            .options(selectinload(SlotAlert.user), selectinload(SlotAlert.pitch_config))
            .filter(
                PitchConfig.physical_pitch_id == event.physical_pitch_id,
                SlotAlert.is_active.is_(True),
                SlotAlert.start_time < end_utc,
                SlotAlert.end_time > start_utc,
                SlotAlert.end_time >= now_utc,
                SlotAlert.user_id != event.cancelled_by_user_id,
            )
            .all()
        )
        if not alerts:
            return

        grouped_recipients: dict[tuple[str, str], dict[int, User]] = defaultdict(dict)
        triggered_any = False
        for alert in alerts:
            is_free, _ = check_pitch_config_availability(
                db=db,
                config=alert.pitch_config,
                start_time=alert.start_time,
                end_time=alert.end_time,
                lock_pitch=False,
            )
            if not is_free:
                continue

            alert.is_active = False
            alert.notified_at = now_utc
            triggered_any = True
            slot_label = ensure_utc(alert.start_time).strftime("%d/%m %H:%M")
            key = (alert.pitch_config.label, slot_label)
            if alert.user is not None:
                grouped_recipients[key][alert.user_id] = alert.user

        if not triggered_any:
            return

        db.commit()

        for (pitch_label, slot_label), user_map in grouped_recipients.items():
            recipients = list(user_map.values())
            message = (
                f"Si è liberato lo slot '{pitch_label}' ({slot_label} UTC) "
                f"al {event.center_name}! Prenotalo subito."
            )
            await create_and_push_notifications_batch(
                db=db,
                recipients=recipients,
                notif_type=NotificationType.SLOT_FREED,
                message=message,
            )


class SlotEventPublisher:
    """Subject (Publisher) del pattern Observer per gli avvisi 'Avvisami se si libera'."""

    def __init__(self) -> None:
        self._observers: list[SlotObserver] = []

    def attach(self, observer: SlotObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: SlotObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    async def notify(self, event: SlotFreedEvent, db: Session) -> None:
        for observer in list(self._observers):
            await observer.update(event, db)


slot_event_publisher = SlotEventPublisher()
slot_event_publisher.attach(SlotFreedNotificationObserver())
