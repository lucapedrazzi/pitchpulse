from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum as SqlEnum, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import PlayerPosition, UserRole


class User(Base):
    """Utente della piattaforma (Giocatore, Gestore Centro o Admin)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SqlEnum(UserRole, name="user_role"),
        default=UserRole.PLAYER,
        nullable=False,
    )
    preferred_position: Mapped[PlayerPosition] = mapped_column(
        SqlEnum(PlayerPosition, name="player_position"),
        default=PlayerPosition.JOLLY,
        nullable=False,
    )
    city: Mapped[str] = mapped_column(String(100), default="Modena", nullable=False)
    notify_open_matches: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_play_time: Mapped[str | None] = mapped_column(String(50), nullable=True)
    preferred_play_days: Mapped[str | None] = mapped_column(String(30), nullable=True)
    skill_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    managed_centers = relationship("Center", back_populates="manager")
    organized_bookings = relationship("Booking", back_populates="organizer")
    lobby_participations = relationship("LobbyParticipant", back_populates="user")
    reported_tickets = relationship("MaintenanceTicket", back_populates="reporter")
    notifications = relationship("Notification", back_populates="user")
