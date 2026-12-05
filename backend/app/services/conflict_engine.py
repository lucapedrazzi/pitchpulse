from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session, selectinload

from app.models.booking import Booking
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import (
    BookingStatus,
    PartnershipStatus,
    PitchStatus,
    TicketStatus,
)
from app.models.maintenance import MaintenanceTicket
from app.services.ticket_strategies import get_ticket_impact_strategy

NIGHT_START_HOUR = 18
OPENING_HOUR = 9
CLOSING_HOUR = 23


def ensure_utc(dt: datetime) -> datetime:
    """Normalizza un datetime in UTC timezone-aware per confronti coerenti con PostgreSQL."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def zones_overlap(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    """Verifica se due intervalli spaziali [start, end] su un terreno modulare si sovrappongono."""
    return start_a < end_b and end_a > start_b


def is_night_slot(start_time: datetime, end_time: datetime) -> bool:
    """Determina se la fascia oraria richiede illuminazione artificiale (dalle 18:00 in poi)."""
    start_utc = ensure_utc(start_time)
    end_utc = ensure_utc(end_time)
    return (
        start_utc.hour >= NIGHT_START_HOUR
        or end_utc.hour > NIGHT_START_HOUR
        or (end_utc.hour == NIGHT_START_HOUR and end_utc.minute > 0)
    )


def check_pitch_config_availability(
    db: Session,
    config: PitchConfig,
    start_time: datetime,
    end_time: datetime,
    exclude_booking_id: int | None = None,
    lock_pitch: bool = False,
) -> tuple[bool, str | None]:
    """
    Motore anti-conflitto per campi modulari [0..100] e manutenzione.

    Se lock_pitch=True acquisisce un lock esclusivo (SELECT ... FOR UPDATE) sulla riga
    del terreno fisico padre per prevenire race condition e phantom read tra configurazioni diverse.
    """
    start_utc = ensure_utc(start_time)
    end_utc = ensure_utc(end_time)

    pitch_query = db.query(PhysicalPitch).filter(PhysicalPitch.id == config.physical_pitch_id)
    if lock_pitch:
        # populate_existing() evita letture stantie dall'identity map dopo l'acquisizione del lock
        pitch_query = pitch_query.populate_existing().with_for_update()
    physical_pitch = pitch_query.one()

    if lock_pitch:
        config = (
            db.query(PitchConfig)
            .populate_existing()
            .filter(PitchConfig.id == config.id)
            .one_or_none()
        )
        if config is None:
            return False, "Configurazione campo non più disponibile"

    center = (
        db.query(Center).populate_existing().filter(Center.id == physical_pitch.center_id).one()
        if lock_pitch
        else physical_pitch.center
    )
    if not config.is_active:
        return False, "Configurazione campo attualmente disattivata"
    if center.partnership_status != PartnershipStatus.APPROVED:
        return False, "Centro sportivo non ancora approvato sulla piattaforma"

    night = is_night_slot(start_utc, end_utc)
    if physical_pitch.status == PitchStatus.MAINTENANCE:
        return False, "Campo bloccato per manutenzione straordinaria"
    if physical_pitch.status == PitchStatus.LIGHTING_FAULT and night:
        return False, "Guasto all'impianto di illuminazione per le fasce serali"

    # Verifica dei ticket di manutenzione attivi sul terreno fisico
    active_tickets = (
        db.query(MaintenanceTicket)
        .filter(
            MaintenanceTicket.physical_pitch_id == physical_pitch.id,
            MaintenanceTicket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS]),
        )
        .all()
    )
    for ticket in active_tickets:
        blocked, block_reason = get_ticket_impact_strategy(ticket.severity).affects_slot(
            ticket, config, is_night=night
        )
        if blocked:
            return False, block_reason

    # Verifica di prenotazioni confermate sovrapposte sullo stesso terreno fisico
    overlapping_query = (
        db.query(Booking)
        .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
        .options(selectinload(Booking.pitch_config))
        .filter(
            PitchConfig.physical_pitch_id == physical_pitch.id,
            Booking.status == BookingStatus.CONFIRMED,
            Booking.start_time < end_utc,
            Booking.end_time > start_utc,
        )
    )
    if exclude_booking_id is not None:
        overlapping_query = overlapping_query.filter(Booking.id != exclude_booking_id)

    for existing in overlapping_query.all():
        existing_cfg = existing.pitch_config
        if existing_cfg.split_group != config.split_group:
            return (
                False,
                f"Terreno già impegnato nello stesso orario con configurazione incompatibile ({existing_cfg.label})",
            )
        if zones_overlap(
            config.zone_start,
            config.zone_end,
            existing_cfg.zone_start,
            existing_cfg.zone_end,
        ):
            return False, f"Slot già occupato ({existing_cfg.label})"

    return True, None


def get_day_availability_for_center(
    db: Session,
    center_id: int,
    target_date: date,
) -> list[dict]:
    """Calcola la griglia oraria (09:00-23:00 UTC) per tutte le configurazioni attive di un centro."""
    pitches = (
        db.query(PhysicalPitch)
        .options(selectinload(PhysicalPitch.configs))
        .filter(PhysicalPitch.center_id == center_id)
        .order_by(PhysicalPitch.id.asc())
        .all()
    )

    day_start = datetime.combine(target_date, time(OPENING_HOUR, 0), tzinfo=timezone.utc)
    day_end = datetime.combine(target_date, time(CLOSING_HOUR, 0), tzinfo=timezone.utc)

    # Carica in un'unica query le richieste pendenti della giornata per evitare query ripetute nel ciclo
    pending_bookings = (
        db.query(Booking)
        .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
        .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
        .filter(
            PhysicalPitch.center_id == center_id,
            Booking.status == BookingStatus.PENDING_APPROVAL,
            Booking.start_time < day_end,
            Booking.end_time > day_start,
        )
        .all()
    )

    availability_rows: list[dict] = []
    for pitch in pitches:
        active_configs = sorted(
            (cfg for cfg in pitch.configs if cfg.is_active),
            key=lambda c: (-c.format, c.zone_start),
        )
        for cfg in active_configs:
            slots: list[dict] = []
            for hour in range(OPENING_HOUR, CLOSING_HOUR):
                slot_start = datetime.combine(target_date, time(hour, 0), tzinfo=timezone.utc)
                slot_end = slot_start + timedelta(hours=1)

                is_free, reason = check_pitch_config_availability(
                    db=db,
                    config=cfg,
                    start_time=slot_start,
                    end_time=slot_end,
                    lock_pitch=False,
                )
                if not is_free:
                    slot_status = "UNAVAILABLE"
                else:
                    has_pending = any(
                        b.pitch_config_id == cfg.id
                        and ensure_utc(b.start_time) < slot_end
                        and ensure_utc(b.end_time) > slot_start
                        for b in pending_bookings
                    )
                    if has_pending:
                        slot_status = "PENDING_APPROVAL"
                        reason = "Richiesta di divisione già in attesa di conferma del gestore"
                    else:
                        slot_status = "AVAILABLE"

                slots.append(
                    {
                        "start_time": slot_start,
                        "end_time": slot_end,
                        "status": slot_status,
                        "reason": reason,
                    }
                )

            availability_rows.append(
                {
                    "pitch_config_id": cfg.id,
                    "label": cfg.label,
                    "format": cfg.format,
                    "split_group": cfg.split_group,
                    "physical_pitch_id": pitch.id,
                    "physical_pitch_name": pitch.name,
                    "is_covered": pitch.is_covered,
                    "requires_approval": cfg.requires_approval,
                    "price_per_hour": cfg.price_per_hour,
                    "slots": slots,
                }
            )

    return availability_rows
