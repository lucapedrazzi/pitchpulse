from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from app.models.enums import BookingStatus, NeededPosition, SplitGroup
from app.services.conflict_engine import ensure_utc

MatchSkillLevel = Literal["ANY", "PRINCIPIANTE", "INTERMEDIO", "COMPETITIVO"]


class BookingCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    pitch_config_id: int
    start_time: datetime
    end_time: datetime
    open_lobby: bool = False
    missing_players: int = Field(default=0, ge=0, le=21)
    needed_position: NeededPosition = NeededPosition.ANY
    needed_roles: str | None = Field(default=None, max_length=200)
    skill_level: MatchSkillLevel = "ANY"
    price_per_player: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_times_and_lobby(self):
        start_utc = ensure_utc(self.start_time)
        end_utc = ensure_utc(self.end_time)
        if end_utc <= start_utc:
            raise ValueError("end_time deve essere successivo a start_time")
        duration = end_utc - start_utc
        if duration < timedelta(minutes=30) or duration > timedelta(hours=4):
            raise ValueError("La durata della prenotazione deve essere compresa tra 30 minuti e 4 ore")
        if self.open_lobby and self.missing_players < 1:
            raise ValueError("Se apri la bacheca 'Manca il Decimo', indica almeno 1 giocatore mancante")
        self.start_time = start_utc
        self.end_time = end_utc
        return self


class BookingUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    open_lobby: bool | None = None
    missing_players: int | None = Field(default=None, ge=0, le=21)
    needed_position: NeededPosition | None = None
    needed_roles: str | None = Field(default=None, max_length=200)
    skill_level: MatchSkillLevel | None = None
    price_per_player: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("open_lobby", "missing_players", "needed_position", "skill_level")
    @classmethod
    def reject_null_required_fields(cls, value):
        if value is None:
            raise ValueError("Questo campo non può essere null")
        return value


class SplitDecision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    approve: bool
    manager_note: str | None = Field(default=None, max_length=300)


class LobbyJoinRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    chosen_role: str = Field(default="Movimento", min_length=2, max_length=80)


class LobbyParticipantOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    chosen_role: str
    joined_at: datetime

    @field_serializer("joined_at")
    def serialize_joined_at(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()


class BookingOut(BaseModel):
    id: int
    pitch_config_id: int
    pitch_config_label: str
    pitch_format: int
    split_group: SplitGroup
    physical_pitch_id: int
    physical_pitch_name: str
    center_id: int
    center_name: str
    center_address: str = ""
    center_city: str = ""
    organizer_id: int
    organizer_name: str
    start_time: datetime
    end_time: datetime
    status: BookingStatus
    open_lobby: bool
    missing_players: int
    needed_position: NeededPosition
    needed_roles: str | None
    skill_level: str = "ANY"
    price_per_player: float | None
    notes: str | None
    created_at: datetime
    participants: list[LobbyParticipantOut] = []

    @field_serializer("start_time", "end_time", "created_at")
    def serialize_utc_datetimes(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()


class SlotAvailabilityOut(BaseModel):
    start_time: datetime
    end_time: datetime
    status: str  # AVAILABLE | PENDING_APPROVAL | UNAVAILABLE
    reason: str | None = None

    @field_serializer("start_time", "end_time")
    def serialize_slot_datetimes(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()


class PitchConfigAvailabilityOut(BaseModel):
    pitch_config_id: int
    label: str
    format: int
    split_group: SplitGroup
    physical_pitch_id: int
    physical_pitch_name: str
    is_covered: bool
    requires_approval: bool
    price_per_hour: float
    slots: list[SlotAvailabilityOut]


class SlotAlertCreate(BaseModel):
    pitch_config_id: int
    start_time: datetime
    end_time: datetime

    @model_validator(mode="after")
    def validate_window(self):
        start_utc = ensure_utc(self.start_time)
        end_utc = ensure_utc(self.end_time)
        if end_utc <= start_utc:
            raise ValueError("end_time deve essere successivo a start_time")
        self.start_time = start_utc
        self.end_time = end_utc
        return self


class SlotAlertOut(BaseModel):
    id: int
    user_id: int
    pitch_config_id: int
    pitch_config_label: str
    center_id: int
    center_name: str
    start_time: datetime
    end_time: datetime
    is_active: bool
    created_at: datetime

    @field_serializer("start_time", "end_time", "created_at")
    def serialize_alert_datetimes(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()
