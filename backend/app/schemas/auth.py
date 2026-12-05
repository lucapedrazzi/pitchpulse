from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.models.enums import PlayerPosition, UserRole
from app.services.conflict_engine import ensure_utc

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
SkillLevelLiteral = Literal["PRINCIPIANTE", "INTERMEDIO", "COMPETITIVO"]


class UserRegister(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(..., min_length=5, max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: UserRole = UserRole.PLAYER
    preferred_position: PlayerPosition = PlayerPosition.JOLLY
    city: str = Field(default="Modena", min_length=2, max_length=100)
    notify_open_matches: bool = True
    telegram_chat_id: str | None = Field(default=None, max_length=64)


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(..., pattern=EMAIL_PATTERN)
    password: str


class GoogleAuthRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    credential: str = Field(..., min_length=20)
    mode: Literal["login", "register"] = "login"
    role: UserRole = UserRole.PLAYER
    preferred_position: PlayerPosition = PlayerPosition.JOLLY
    city: str = Field(default="Modena", min_length=2, max_length=100)
    notify_open_matches: bool = True


class GoogleConfigOut(BaseModel):
    enabled: bool
    client_id: str | None = None


class UserPreferencesUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    age: int | None = Field(default=None, ge=10, le=100)
    preferred_position: PlayerPosition | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    preferred_play_time: str | None = Field(default=None, max_length=50)
    preferred_play_days: str | None = Field(default=None, max_length=30)
    skill_level: SkillLevelLiteral | None = None
    notify_open_matches: bool | None = None
    telegram_chat_id: str | None = Field(default=None, max_length=64)

    @field_validator("skill_level", mode="before")
    @classmethod
    def empty_skill_to_none(cls, value):
        if value == "":
            return None
        return value


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole
    preferred_position: PlayerPosition
    city: str
    age: int | None = None
    preferred_play_time: str | None = None
    preferred_play_days: str | None = None
    skill_level: str | None = None
    notify_open_matches: bool
    telegram_chat_id: str | None
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return ensure_utc(value).isoformat()

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SessionOut(BaseModel):
    authenticated: bool
    user: UserOut | None = None


class UserStatsOut(BaseModel):
    bookings_organized: int
    lobby_matches: int
    average_share: float | None = None
