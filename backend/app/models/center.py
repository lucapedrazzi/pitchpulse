from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum as SqlEnum, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import PartnershipStatus, PitchStatus, SplitGroup, SurfaceType


class Center(Base):
    """Centro sportivo cittadino convenzionato o in attesa di approvazione."""

    __tablename__ = "centers"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="Modena", nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    partnership_status: Mapped[PartnershipStatus] = mapped_column(
        SqlEnum(PartnershipStatus, name="partnership_status"),
        default=PartnershipStatus.PENDING,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    manager = relationship("User", back_populates="managed_centers")
    physical_pitches = relationship(
        "PhysicalPitch",
        back_populates="center",
        cascade="all, delete-orphan",
    )


class PhysicalPitch(Base):
    """Terreno fisico reale su cui possono esistere più configurazioni prenotabili."""

    __tablename__ = "physical_pitches"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    center_id: Mapped[int] = mapped_column(ForeignKey("centers.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    surface_type: Mapped[SurfaceType] = mapped_column(
        SqlEnum(SurfaceType, name="surface_type"),
        default=SurfaceType.SYNTHETIC,
        nullable=False,
    )
    is_covered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_lighting: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[PitchStatus] = mapped_column(
        SqlEnum(PitchStatus, name="pitch_status"),
        default=PitchStatus.ACTIVE,
        nullable=False,
    )

    center = relationship("Center", back_populates="physical_pitches")
    configs = relationship(
        "PitchConfig",
        back_populates="physical_pitch",
        cascade="all, delete-orphan",
    )
    tickets = relationship(
        "MaintenanceTicket",
        back_populates="physical_pitch",
        cascade="all, delete-orphan",
    )


class PitchConfig(Base):
    """Configurazione prenotabile di un terreno (es. Intero 11, Metà Nord 7, Settore A 5)."""

    __tablename__ = "pitch_configs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    physical_pitch_id: Mapped[int] = mapped_column(
        ForeignKey("physical_pitches.id"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(150), nullable=False)
    format: Mapped[int] = mapped_column(Integer, nullable=False)  # 5, 7, 9, 11
    split_group: Mapped[SplitGroup] = mapped_column(
        SqlEnum(SplitGroup, name="split_group"),
        nullable=False,
    )
    zone_start: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    zone_end: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    price_per_hour: Mapped[float] = mapped_column(Float, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    physical_pitch = relationship("PhysicalPitch", back_populates="configs")
    bookings = relationship("Booking", back_populates="pitch_config")
