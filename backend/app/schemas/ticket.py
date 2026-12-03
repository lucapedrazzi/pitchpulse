from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import TicketCategory, TicketSeverity, TicketStatus


class TicketUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=150)
    description: str | None = Field(default=None, min_length=5, max_length=1000)
    category: TicketCategory | None = None
    severity: TicketSeverity | None = None
    status: TicketStatus | None = None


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
