"""Channel Strategy Pattern per recapitare le notifiche su più canali disaccoppiati."""

from abc import ABC, abstractmethod

import httpx
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.enums import NotificationType
from app.models.maintenance import Notification
from app.models.user import User
from app.services.conflict_engine import ensure_utc
from app.services.ws_manager import ws_manager


class NotificationChannel(ABC):
    """Interfaccia Strategy per un singolo canale di recapito notifiche."""

    @abstractmethod
    async def send(self, notification: Notification, recipient: User | None) -> None:
        """Recapita la notifica al destinatario tramite il canale specifico."""


class WebSocketChannel(NotificationChannel):
    """Canale real-time verso la campanella e i toast del browser connesso."""

    async def send(self, notification: Notification, recipient: User | None) -> None:
        await ws_manager.send_to_user(
            notification.user_id,
            "NOTIFICATION",
            {
                "id": notification.id,
                "type": notification.type.value,
                "message": notification.message,
                "is_read": notification.is_read,
                "created_at": ensure_utc(notification.created_at).isoformat(),
            },
        )


class TelegramChannel(NotificationChannel):
    """Canale secondario asincrono tramite Telegram Bot API (se configurato)."""

    async def send(self, notification: Notification, recipient: User | None) -> None:
        if not settings.telegram_bot_token or recipient is None or not recipient.telegram_chat_id:
            return
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    url,
                    json={
                        "chat_id": recipient.telegram_chat_id,
                        "text": f"[PitchPulse] {notification.message}",
                    },
                )
        except Exception:
            # Un timeout o errore di rete verso Telegram non deve mai bloccare il flusso principale
            pass


class NotificationDispatcher:
    """Coordina l'invio su tutti i canali registrati (WebSocket, Telegram, ecc.)."""

    def __init__(self) -> None:
        self._channels: list[NotificationChannel] = []

    def register(self, channel: NotificationChannel) -> None:
        if channel not in self._channels:
            self._channels.append(channel)

    async def dispatch(self, notification: Notification, recipient: User | None) -> None:
        for channel in self._channels:
            await channel.send(notification, recipient)


notification_dispatcher = NotificationDispatcher()
notification_dispatcher.register(WebSocketChannel())
notification_dispatcher.register(TelegramChannel())


async def create_and_push_notification(
    db: Session,
    user_id: int,
    notif_type: NotificationType,
    message: str,
) -> Notification:
    """Salva la notifica su PostgreSQL e delega il recapito a NotificationDispatcher."""
    notification = Notification(
        user_id=user_id,
        type=notif_type,
        message=message,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)

    recipient = db.get(User, user_id)
    await notification_dispatcher.dispatch(notification, recipient)
    return notification


async def create_and_push_notifications_batch(
    db: Session,
    recipients: list[User],
    notif_type: NotificationType,
    message: str,
) -> list[Notification]:
    """Salva tutte le notifiche in un'unica transazione e le recapita ai destinatari."""
    if not recipients:
        return []

    notifications = [
        Notification(
            user_id=recipient.id,
            type=notif_type,
            message=message,
        )
        for recipient in recipients
    ]
    db.add_all(notifications)
    db.flush()
    notif_ids = [n.id for n in notifications]
    db.commit()

    persisted = (
        db.query(Notification)
        .options(joinedload(Notification.user))
        .filter(Notification.id.in_(notif_ids))
        .all()
    )
    by_id = {n.id: n for n in persisted}
    ordered = [by_id[nid] for nid in notif_ids if nid in by_id]

    for notification in ordered:
        await notification_dispatcher.dispatch(notification, notification.user)
    return ordered
