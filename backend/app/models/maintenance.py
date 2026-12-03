from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum as SqlEnum, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import NotificationType, TicketCategory, TicketSeverity, TicketStatus


class MaintenanceTicket(Base):
    """Segnalazione guasto su un terreno fisico con coordinate SVG e foto opzionale."""

    __tablename__ = "maintenance_tickets"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    physical_pitch_id: Mapped[int] = mapped_column(
        ForeignKey("physical_pitches.id"),
        nullable=False,
    )
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    category: Mapped[TicketCategory] = mapped_column(
        SqlEnum(TicketCategory, name="ticket_category"),
        nullable=False,
    )
    severity: Mapped[TicketSeverity] = mapped_column(
        SqlEnum(TicketSeverity, name="ticket_severity"),
        default=TicketSeverity.LOW,
        nullable=False,
    )
    status: Mapped[TicketStatus] = mapped_column(
        SqlEnum(TicketStatus, name="ticket_status"),
        default=TicketStatus.OPEN,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    coord_x: Mapped[float] = mapped_column(Float, nullable=False)  # 0..100 lunghezza
    coord_y: Mapped[float] = mapped_column(Float, nullable=False)  # 0..100 larghezza
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    physical_pitch = relationship("PhysicalPitch", back_populates="tickets")
    reporter = relationship("User", back_populates="reported_tickets")


class Notification(Base):
    """Notifica persistente per campanella in-app (divisioni, adesioni lobby, guasti)."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    type: Mapped[NotificationType] = mapped_column(
        SqlEnum(NotificationType, name="notification_type"),
        nullable=False,
    )
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="notifications")
