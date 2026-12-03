from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PlayerPosition, UserRole

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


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


class UserPreferencesUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    preferred_position: PlayerPosition | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    notify_open_matches: bool | None = None
    telegram_chat_id: str | None = Field(default=None, max_length=64)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole
    preferred_position: PlayerPosition
    city: str
    notify_open_matches: bool
    telegram_chat_id: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
