"""Service Layer per prenotazioni modulari, approvazioni divisione, bacheca e avvisi slot."""

from datetime import date, datetime, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.models.booking import Booking, LobbyParticipant, SlotAlert
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import (
    BookingStatus,
    NeededPosition,
    NotificationType,
    PartnershipStatus,
    UserRole,
)
from app.models.user import User
from app.schemas.booking import (
    BookingCreate,
    BookingOut,
    BookingUpdate,
    LobbyJoinRequest,
    LobbyParticipantOut,
    PitchConfigAvailabilityOut,
    SlotAlertCreate,
    SlotAlertOut,
    SplitDecision,
)
from app.services.conflict_engine import (
    check_pitch_config_availability,
    ensure_utc,
    get_day_availability_for_center,
)
from app.services.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    SlotConflictError,
)
from app.services.match_observer import (
    LobbyOpenedEvent,
    SlotFreedEvent,
    match_event_publisher,
    slot_event_publisher,
)
from app.services.notifier import create_and_push_notification
from app.services.ws_manager import ws_manager


class BookingService:
    """Incapsula logica di dominio su disponibilità, prenotazioni, bacheca e avvisi slot."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _booking_query(self):
        return self.db.query(Booking).options(
            selectinload(Booking.pitch_config)
            .selectinload(PitchConfig.physical_pitch)
            .selectinload(PhysicalPitch.center),
            selectinload(Booking.organizer),
            selectinload(Booking.participants).selectinload(LobbyParticipant.user),
        )

    def _slot_alert_query(self):
        return self.db.query(SlotAlert).options(
            selectinload(SlotAlert.pitch_config)
            .selectinload(PitchConfig.physical_pitch)
            .selectinload(PhysicalPitch.center)
        )

    @staticmethod
    def _serialize_booking(booking: Booking) -> BookingOut:
        cfg = booking.pitch_config
        pitch = cfg.physical_pitch
        center = pitch.center
        return BookingOut(
            id=booking.id,
            pitch_config_id=cfg.id,
            pitch_config_label=cfg.label,
            pitch_format=cfg.format,
            split_group=cfg.split_group,
            physical_pitch_id=pitch.id,
            physical_pitch_name=pitch.name,
            center_id=center.id,
            center_name=center.name,
            center_address=center.address or "",
            center_city=center.city or "",
            organizer_id=booking.organizer_id,
            organizer_name=booking.organizer.full_name,
            start_time=booking.start_time,
            end_time=booking.end_time,
            status=booking.status,
            open_lobby=booking.open_lobby,
            missing_players=booking.missing_players,
            needed_position=booking.needed_position,
            needed_roles=booking.needed_roles,
            skill_level=booking.skill_level or "ANY",
            price_per_player=booking.price_per_player,
            notes=booking.notes,
            created_at=booking.created_at,
            participants=[
                LobbyParticipantOut(
                    id=p.id,
                    user_id=p.user_id,
                    user_name=p.user.full_name,
                    chosen_role=p.chosen_role,
                    joined_at=p.joined_at,
                )
                for p in booking.participants
            ],
        )

    @staticmethod
    def _serialize_slot_alert(alert: SlotAlert) -> SlotAlertOut:
        cfg = alert.pitch_config
        center = cfg.physical_pitch.center
        return SlotAlertOut(
            id=alert.id,
            user_id=alert.user_id,
            pitch_config_id=alert.pitch_config_id,
            pitch_config_label=cfg.label,
            center_id=center.id,
            center_name=center.name,
            start_time=alert.start_time,
            end_time=alert.end_time,
            is_active=alert.is_active,
            created_at=alert.created_at,
        )

    @staticmethod
    def _build_lobby_event(booking: Booking) -> LobbyOpenedEvent:
        cfg = booking.pitch_config
        pitch = cfg.physical_pitch
        center = pitch.center
        return LobbyOpenedEvent(
            booking_id=booking.id,
            organizer_id=booking.organizer_id,
            center_name=center.name,
            center_city=center.city,
            pitch_label=cfg.label,
            pitch_format=cfg.format,
            start_time=booking.start_time,
            missing_players=booking.missing_players,
            needed_position=booking.needed_position,
            already_participant_ids={p.user_id for p in booking.participants},
        )

    def _lock_pending_booking(self, booking_id: int) -> Booking:
        """Acquisisce un lock esclusivo FOR UPDATE su Booking e riverifica PENDING_APPROVAL."""
        locked_booking = (
            self.db.query(Booking)
            .filter(Booking.id == booking_id)
            .populate_existing()
            .with_for_update()
            .first()
        )
        if locked_booking is None:
            self.db.rollback()
            raise NotFoundError("Prenotazione non trovata")
        if locked_booking.status != BookingStatus.PENDING_APPROVAL:
            self.db.rollback()
            raise BusinessRuleError("Questa prenotazione non è in attesa di approvazione")
        return locked_booking

    def get_center_availability(
        self,
        center_id: int,
        target_date: date,
    ) -> list[PitchConfigAvailabilityOut]:
        center = self.db.get(Center, center_id)
        if center is None or center.partnership_status != PartnershipStatus.APPROVED:
            raise NotFoundError("Centro sportivo non trovato o non ancora approvato")
        return get_day_availability_for_center(self.db, center_id=center_id, target_date=target_date)

    def list_open_lobbies(
        self,
        pitch_format: int | None = None,
        center_id: int | None = None,
        needed_position: NeededPosition | None = None,
        skill_level: str | None = None,
    ) -> list[BookingOut]:
        now_utc = datetime.now(timezone.utc)
        query = (
            self._booking_query()
            .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
            .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
            .filter(
                Booking.status == BookingStatus.CONFIRMED,
                Booking.open_lobby.is_(True),
                Booking.missing_players > 0,
                Booking.end_time >= now_utc,
            )
        )
        if pitch_format is not None:
            query = query.filter(PitchConfig.format == pitch_format)
        if center_id is not None:
            query = query.filter(PhysicalPitch.center_id == center_id)
        if needed_position is not None:
            query = query.filter(Booking.needed_position == needed_position)
        if skill_level is not None and skill_level != "ANY":
            query = query.filter(Booking.skill_level == skill_level)

        bookings = query.order_by(Booking.start_time.asc()).all()
        return [self._serialize_booking(b) for b in bookings]

    def list_my_bookings(self, current_user: User) -> list[BookingOut]:
        bookings = (
            self._booking_query()
            .outerjoin(LobbyParticipant, LobbyParticipant.booking_id == Booking.id)
            .filter(
                or_(
                    Booking.organizer_id == current_user.id,
                    LobbyParticipant.user_id == current_user.id,
                )
            )
            .distinct()
            .order_by(Booking.start_time.desc())
            .all()
        )
        return [self._serialize_booking(b) for b in bookings]

    def list_pending_splits(self, current_user: User) -> list[BookingOut]:
        query = (
            self._booking_query()
            .join(PitchConfig, Booking.pitch_config_id == PitchConfig.id)
            .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
            .join(Center, PhysicalPitch.center_id == Center.id)
            .filter(Booking.status == BookingStatus.PENDING_APPROVAL)
        )
        if current_user.role != UserRole.PLATFORM_ADMIN:
            query = query.filter(Center.manager_id == current_user.id)

        bookings = query.order_by(Booking.start_time.asc()).all()
        return [self._serialize_booking(b) for b in bookings]

    async def create_booking(self, payload: BookingCreate, current_user: User) -> BookingOut:
        config = (
            self.db.query(PitchConfig)
            .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
            .filter(PitchConfig.id == payload.pitch_config_id)
            .first()
        )
        if config is None:
            raise NotFoundError("Configurazione campo non trovata")

        is_available, reason = check_pitch_config_availability(
            db=self.db,
            config=config,
            start_time=payload.start_time,
            end_time=payload.end_time,
            lock_pitch=True,
        )
        if not is_available:
            self.db.rollback()
            raise SlotConflictError(reason or "Slot non disponibile")

        initial_status = (
            BookingStatus.PENDING_APPROVAL if config.requires_approval else BookingStatus.CONFIRMED
        )
        booking = Booking(
            pitch_config_id=config.id,
            organizer_id=current_user.id,
            start_time=payload.start_time,
            end_time=payload.end_time,
            status=initial_status,
            open_lobby=payload.open_lobby,
            missing_players=payload.missing_players if payload.open_lobby else 0,
            needed_position=payload.needed_position,
            needed_roles=payload.needed_roles.strip() if payload.needed_roles else None,
            skill_level=payload.skill_level,
            price_per_player=payload.price_per_player,
            notes=payload.notes.strip() if payload.notes else None,
        )
        self.db.add(booking)
        self.db.commit()
        self.db.refresh(booking)

        center = config.physical_pitch.center
        if initial_status == BookingStatus.PENDING_APPROVAL:
            slot_label = payload.start_time.strftime("%d/%m %H:%M")
            await create_and_push_notification(
                db=self.db,
                user_id=center.manager_id,
                notif_type=NotificationType.SPLIT_REQUESTED,
                message=f"{current_user.full_name} ha richiesto la divisione '{config.label}' ({slot_label} UTC).",
            )

        await ws_manager.broadcast(
            "SLOT_UPDATED",
            {
                "center_id": center.id,
                "pitch_config_id": config.id,
                "booking_id": booking.id,
            },
        )
        loaded = self._booking_query().filter(Booking.id == booking.id).one()
        if booking.open_lobby and booking.status == BookingStatus.CONFIRMED:
            await match_event_publisher.notify(self._build_lobby_event(loaded), self.db)

        return self._serialize_booking(loaded)

    async def decide_split_request(
        self,
        booking_id: int,
        payload: SplitDecision,
        current_user: User,
    ) -> BookingOut:
        booking = self._booking_query().filter(Booking.id == booking_id).first()
        if booking is None:
            raise NotFoundError("Prenotazione non trovata")

        config = booking.pitch_config
        center = config.physical_pitch.center
        if current_user.role != UserRole.PLATFORM_ADMIN and center.manager_id != current_user.id:
            raise ForbiddenError("Non sei il gestore di questo impianto")
        if booking.status != BookingStatus.PENDING_APPROVAL:
            raise BusinessRuleError("Questa prenotazione non è in attesa di approvazione")

        slot_label = ensure_utc(booking.start_time).strftime("%d/%m %H:%M")
        if payload.approve:
            # Mantiene l'ordine globale dei lock (PhysicalPitch -> Booking) contro deadlock e TOCTOU
            is_available, reason = check_pitch_config_availability(
                db=self.db,
                config=config,
                start_time=booking.start_time,
                end_time=booking.end_time,
                exclude_booking_id=booking.id,
                lock_pitch=True,
            )
            if not is_available:
                self.db.rollback()
                raise SlotConflictError(reason or "Slot non disponibile")

            booking = self._lock_pending_booking(booking_id)
            booking.status = BookingStatus.CONFIRMED
            notif_type = NotificationType.SPLIT_APPROVED
            notif_msg = f"Divisione approvata per '{config.label}' ({slot_label} UTC) al {center.name}!"
        else:
            booking = self._lock_pending_booking(booking_id)
            booking.status = BookingStatus.REJECTED
            booking.open_lobby = False
            notif_type = NotificationType.SPLIT_REJECTED
            reason_suffix = f" Motivo: {payload.manager_note.strip()}" if payload.manager_note else ""
            notif_msg = (
                f"Richiesta divisione '{config.label}' ({slot_label} UTC) non disponibile.{reason_suffix}"
            )

        self.db.commit()
        await create_and_push_notification(
            db=self.db,
            user_id=booking.organizer_id,
            notif_type=notif_type,
            message=notif_msg,
        )

        await ws_manager.broadcast(
            "SLOT_UPDATED",
            {
                "center_id": center.id,
                "pitch_config_id": config.id,
                "booking_id": booking.id,
            },
        )
        loaded = self._booking_query().filter(Booking.id == booking.id).one()
        if booking.open_lobby and booking.status == BookingStatus.CONFIRMED:
            await match_event_publisher.notify(self._build_lobby_event(loaded), self.db)

        return self._serialize_booking(loaded)

    async def update_booking(
        self,
        booking_id: int,
        payload: BookingUpdate,
        current_user: User,
    ) -> BookingOut:
        booking = self._booking_query().filter(Booking.id == booking_id).first()
        if booking is None:
            raise NotFoundError("Prenotazione non trovata")
        if booking.organizer_id != current_user.id:
            raise ForbiddenError("Solo l'organizzatore può modificare questa prenotazione")
        if booking.status in (
            BookingStatus.CANCELLED,
            BookingStatus.REJECTED,
            BookingStatus.MAINT_BLOCKED,
        ):
            raise BusinessRuleError(
                "Impossibile modificare una prenotazione annullata, rifiutata o bloccata per manutenzione"
            )

        prev_open_lobby = booking.open_lobby
        prev_needed_position = booking.needed_position

        non_nullable_fields = {"open_lobby", "missing_players", "needed_position", "skill_level"}
        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if field in non_nullable_fields and value is None:
                continue
            setattr(booking, field, value.strip() if isinstance(value, str) else value)

        if booking.open_lobby and booking.missing_players < 1:
            raise BusinessRuleError(
                "Indica almeno 1 giocatore mancante per mantenere aperta la bacheca"
            )

        self.db.commit()
        loaded = self._booking_query().filter(Booking.id == booking.id).one()
        if (
            loaded.status == BookingStatus.CONFIRMED
            and loaded.open_lobby
            and (not prev_open_lobby or loaded.needed_position != prev_needed_position)
        ):
            await match_event_publisher.notify(self._build_lobby_event(loaded), self.db)
        else:
            await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})

        return self._serialize_booking(loaded)

    async def cancel_booking(self, booking_id: int, current_user: User) -> None:
        booking = self._booking_query().filter(Booking.id == booking_id).first()
        if booking is None:
            raise NotFoundError("Prenotazione non trovata")

        center = booking.pitch_config.physical_pitch.center
        physical_pitch_id = booking.pitch_config.physical_pitch_id
        is_manager = (
            current_user.role == UserRole.CENTER_MANAGER and center.manager_id == current_user.id
        )
        if (
            booking.organizer_id != current_user.id
            and not is_manager
            and current_user.role != UserRole.PLATFORM_ADMIN
        ):
            raise ForbiddenError("Non hai i permessi per annullare questa prenotazione")

        booking.status = BookingStatus.CANCELLED
        booking.open_lobby = False
        self.db.commit()

        await ws_manager.broadcast(
            "SLOT_UPDATED",
            {
                "center_id": center.id,
                "pitch_config_id": booking.pitch_config_id,
                "booking_id": booking.id,
            },
        )
        await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})
        await slot_event_publisher.notify(
            SlotFreedEvent(
                booking_id=booking.id,
                cancelled_by_user_id=current_user.id,
                physical_pitch_id=physical_pitch_id,
                center_id=center.id,
                center_name=center.name,
                start_time=booking.start_time,
                end_time=booking.end_time,
            ),
            self.db,
        )

    async def join_lobby_match(
        self,
        booking_id: int,
        payload: LobbyJoinRequest,
        current_user: User,
    ) -> BookingOut:
        booking = (
            self.db.query(Booking)
            .populate_existing()
            .filter(Booking.id == booking_id)
            .with_for_update()
            .first()
        )
        if booking is None:
            raise NotFoundError("Partita non trovata")
        if (
            booking.status != BookingStatus.CONFIRMED
            or not booking.open_lobby
            or booking.missing_players < 1
        ):
            raise ConflictError("La bacheca per questa partita è chiusa o al completo")
        if ensure_utc(booking.end_time) < datetime.now(timezone.utc):
            raise ConflictError("Questa partita è già terminata")
        if booking.organizer_id == current_user.id:
            raise BusinessRuleError("Sei già l'organizzatore di questa partita")

        already_joined = (
            self.db.query(LobbyParticipant)
            .filter(
                LobbyParticipant.booking_id == booking.id,
                LobbyParticipant.user_id == current_user.id,
            )
            .first()
        )
        if already_joined is not None:
            raise ConflictError("Partecipi già a questa partita")

        participant = LobbyParticipant(
            booking_id=booking.id,
            user_id=current_user.id,
            chosen_role=payload.chosen_role.strip(),
        )
        self.db.add(participant)
        booking.missing_players -= 1
        if booking.missing_players == 0:
            booking.open_lobby = False
        self.db.commit()

        remaining_text = (
            "Squadra ora al completo!"
            if booking.missing_players == 0
            else f"Mancano ancora {booking.missing_players} giocatori."
        )
        await create_and_push_notification(
            db=self.db,
            user_id=booking.organizer_id,
            notif_type=NotificationType.PLAYER_JOINED,
            message=f"{current_user.full_name} si è unito come {participant.chosen_role}! {remaining_text}",
        )
        await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})

        loaded = self._booking_query().filter(Booking.id == booking.id).one()
        return self._serialize_booking(loaded)

    async def leave_lobby_match(self, booking_id: int, current_user: User) -> BookingOut:
        booking = (
            self.db.query(Booking)
            .populate_existing()
            .filter(Booking.id == booking_id)
            .with_for_update()
            .first()
        )
        if booking is None:
            raise NotFoundError("Partita non trovata")

        participant = (
            self.db.query(LobbyParticipant)
            .filter(
                LobbyParticipant.booking_id == booking.id,
                LobbyParticipant.user_id == current_user.id,
            )
            .first()
        )
        if participant is None:
            raise NotFoundError("Non risulti iscritto a questa partita")

        prev_open_lobby = booking.open_lobby
        self.db.delete(participant)
        booking.missing_players += 1
        if booking.status == BookingStatus.CONFIRMED:
            booking.open_lobby = True
        self.db.commit()

        loaded = self._booking_query().filter(Booking.id == booking.id).one()
        if not prev_open_lobby and loaded.open_lobby and loaded.status == BookingStatus.CONFIRMED:
            await match_event_publisher.notify(self._build_lobby_event(loaded), self.db)
        else:
            await ws_manager.broadcast("LOBBY_UPDATED", {"booking_id": booking.id})

        return self._serialize_booking(loaded)

    def list_my_slot_alerts(
        self,
        current_user: User,
        center_id: int | None = None,
    ) -> list[SlotAlertOut]:
        now_utc = datetime.now(timezone.utc)
        query = (
            self._slot_alert_query()
            .join(PitchConfig, SlotAlert.pitch_config_id == PitchConfig.id)
            .join(PhysicalPitch, PitchConfig.physical_pitch_id == PhysicalPitch.id)
            .filter(
                SlotAlert.user_id == current_user.id,
                SlotAlert.is_active.is_(True),
                SlotAlert.end_time >= now_utc,
            )
        )
        if center_id is not None:
            query = query.filter(PhysicalPitch.center_id == center_id)
        alerts = query.order_by(SlotAlert.start_time.asc()).all()
        return [self._serialize_slot_alert(a) for a in alerts]

    def create_slot_alert(
        self,
        payload: SlotAlertCreate,
        current_user: User,
    ) -> SlotAlertOut:
        config = (
            self.db.query(PitchConfig)
            .options(selectinload(PitchConfig.physical_pitch).selectinload(PhysicalPitch.center))
            .filter(PitchConfig.id == payload.pitch_config_id)
            .first()
        )
        if (
            config is None
            or not config.is_active
            or config.physical_pitch.center.partnership_status != PartnershipStatus.APPROVED
        ):
            raise NotFoundError("Configurazione campo non trovata o centro non approvato")

        now_utc = datetime.now(timezone.utc)
        if payload.end_time <= now_utc:
            raise BusinessRuleError("Non puoi attivare un avviso su uno slot già trascorso")

        is_available, _ = check_pitch_config_availability(
            db=self.db,
            config=config,
            start_time=payload.start_time,
            end_time=payload.end_time,
            lock_pitch=False,
        )
        if is_available:
            raise ConflictError("Questo slot è già libero: puoi prenotarlo direttamente!")

        existing = (
            self.db.query(SlotAlert)
            .filter(
                SlotAlert.user_id == current_user.id,
                SlotAlert.pitch_config_id == config.id,
                SlotAlert.start_time == payload.start_time,
            )
            .first()
        )
        if existing is not None:
            existing.end_time = payload.end_time
            existing.is_active = True
            existing.notified_at = None
            alert_id = existing.id
        else:
            alert = SlotAlert(
                user_id=current_user.id,
                pitch_config_id=config.id,
                start_time=payload.start_time,
                end_time=payload.end_time,
                is_active=True,
            )
            self.db.add(alert)
            self.db.flush()
            alert_id = alert.id

        self.db.commit()
        loaded = self._slot_alert_query().filter(SlotAlert.id == alert_id).one()
        return self._serialize_slot_alert(loaded)

    def delete_slot_alert(self, alert_id: int, current_user: User) -> None:
        alert = self.db.get(SlotAlert, alert_id)
        if alert is None:
            raise NotFoundError("Avviso slot non trovato")
        if alert.user_id != current_user.id:
            raise ForbiddenError("Non puoi disattivare un avviso di un altro utente")
        self.db.delete(alert)
        self.db.commit()
