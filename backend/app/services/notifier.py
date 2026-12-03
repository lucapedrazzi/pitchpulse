import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models.enums import NotificationType
from app.models.maintenance import Notification
from app.models.user import User
from app.services.ws_manager import ws_manager


async def create_and_push_notification(
    db: Session,
    user_id: int,
    notif_type: NotificationType,
    message: str,
) -> Notification:
    """Salva la notifica su PostgreSQL e la invia in tempo reale via WebSocket e Telegram."""
    notification = Notification(
        user_id=user_id,
        type=notif_type,
        message=message,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)

    await ws_manager.send_to_user(
        user_id,
        "NOTIFICATION",
        {
            "id": notification.id,
            "type": notification.type.value,
            "message": notification.message,
            "is_read": notification.is_read,
            "created_at": notification.created_at.isoformat(),
        },
    )

    # Canale secondario asincrono: se il Bot Telegram è configurato e l'utente ha il Chat ID, invia alert
    if settings.telegram_bot_token:
        user = db.get(User, user_id)
        if user is not None and user.telegram_chat_id:
            await _send_telegram_message(user.telegram_chat_id, message)

    return notification


async def _send_telegram_message(chat_id: str, text: str) -> None:
    """Invia un messaggio Telegram senza bloccare il flusso principale in caso di errori esterni."""
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(url, json={"chat_id": chat_id, "text": f"[PitchPulse] {text}"})
    except Exception:
        # Un timeout o errore di rete verso Telegram non deve far fallire la prenotazione
        pass
