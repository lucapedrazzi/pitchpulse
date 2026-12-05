from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.models.enums import TicketCategory, TicketSeverity, TicketStatus
from app.services.conflict_engine import ensure_utc


class TicketUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=3, max_length=150)
    description: str | None = Field(default=None, min_length=5, max_length=1000)
    category: TicketCategory | None = None
    severity: TicketSeverity | None = None
    status: TicketStatus | None = None

    @field_validator("title", "description", "category", "severity", "status")
    @classmethod
    def reject_null_fields(cls, value):
        if value is None:
            raise ValueError("Questo campo non può essere null")
        return value


class TicketOut(BaseModel):
    id: int
    physical_pitch_id: int
    physical_pitch_name: str
    center_id: int
    center_name: str
    reporter_id: int
    reporter_name: str
    category: TicketCategory
    severity: TicketSeverity
    status: TicketStatus
    title: str
    description: str
    coord_x: float
    coord_y: float
    photo_url: str | None
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()
