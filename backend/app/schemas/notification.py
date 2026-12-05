from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_serializer

from app.models.enums import NotificationType
from app.services.conflict_engine import ensure_utc


class NotificationOut(BaseModel):
    id: int
    type: NotificationType
    message: str
    is_read: bool
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()

    model_config = ConfigDict(from_attributes=True)


class NotificationListOut(BaseModel):
    unread_count: int
    items: list[NotificationOut]
