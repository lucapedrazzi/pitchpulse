from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum as SqlEnum, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import BookingStatus, NeededPosition


class Booking(Base):
    """Prenotazione di una configurazione campo, con eventuale bacheca 'Manca il Decimo'."""

    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    pitch_config_id: Mapped[int] = mapped_column(ForeignKey("pitch_configs.id"), nullable=False)
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    status: Mapped[BookingStatus] = mapped_column(
        SqlEnum(BookingStatus, name="booking_status"),
        default=BookingStatus.CONFIRMED,
        nullable=False,
    )
    open_lobby: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    missing_players: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    needed_position: Mapped[NeededPosition] = mapped_column(
        SqlEnum(NeededPosition, name="needed_position"),
        default=NeededPosition.ANY,
        nullable=False,
    )
    needed_roles: Mapped[str | None] = mapped_column(String(200), nullable=True)
    skill_level: Mapped[str] = mapped_column(String(20), default="ANY", nullable=False)
    price_per_player: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    pitch_config = relationship("PitchConfig", back_populates="bookings")
    organizer = relationship("User", back_populates="organized_bookings")
    participants = relationship(
        "LobbyParticipant",
        back_populates="booking",
        cascade="all, delete-orphan",
    )


class LobbyParticipant(Base):
    """Giocatore che si unisce a una partita aperta sulla bacheca 'Manca il Decimo'."""

    __tablename__ = "lobby_participants"
    __table_args__ = (
        UniqueConstraint("booking_id", "user_id", name="uq_lobby_booking_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    chosen_role: Mapped[str] = mapped_column(String(80), default="Movimento", nullable=False)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    booking = relationship("Booking", back_populates="participants")
    user = relationship("User", back_populates="lobby_participations")


class SlotAlert(Base):
    """Avviso 'Avvisami se si libera' su uno slot occupato (Pattern Observer)."""

    __tablename__ = "slot_alerts"
    __table_args__ = (
        UniqueConstraint("user_id", "pitch_config_id", "start_time", name="uq_slot_alert_user_cfg_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    pitch_config_id: Mapped[int] = mapped_column(
        ForeignKey("pitch_configs.id"), index=True, nullable=False
    )
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    pitch_config = relationship("PitchConfig")
