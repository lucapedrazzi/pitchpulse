"""Script idempotente per popolare PostgreSQL con dati dimostrativi su Modena."""

from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.services.conflict_engine import check_pitch_config_availability
from app.models import (
    Booking,
    Center,
    MaintenanceTicket,
    Notification,
    PhysicalPitch,
    PitchConfig,
    User,
)
from app.models.enums import (
    BookingStatus,
    NeededPosition,
    NotificationType,
    PartnershipStatus,
    PitchStatus,
    PlayerPosition,
    SplitGroup,
    SurfaceType,
    TicketCategory,
    TicketSeverity,
    TicketStatus,
    UserRole,
)


def hash_password(raw_password: str) -> str:
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _find_next_available_slot(
    db: Session, config: PitchConfig, base_start: datetime
) -> tuple[datetime, datetime] | None:
    """Trova il primo slot da 1 ora disponibile nei prossimi 7 giorni."""
    for day_offset in range(7):
        cand_start = base_start + timedelta(days=day_offset)
        cand_end = cand_start + timedelta(hours=1)
        ok, _ = check_pitch_config_availability(
            db, config, cand_start, cand_end, lock_pitch=False
        )
        if ok:
            return cand_start, cand_end
    return None


def ensure_fresh_demo_bookings(db: Session) -> bool:
    """Mantiene almeno una lobby aperta e una richiesta divisione future per la demo live."""
    now_utc = datetime.now(timezone.utc)
    tomorrow_20 = now_utc.replace(hour=20, minute=0, second=0, microsecond=0) + timedelta(days=1)
    changed = False

    has_future_lobby = (
        db.query(Booking)
        .filter(
            Booking.status == BookingStatus.CONFIRMED,
            Booking.open_lobby.is_(True),
            Booking.missing_players > 0,
            Booking.end_time >= now_utc,
        )
        .first()
        is not None
    )
    if not has_future_lobby:
        player_1 = db.query(User).filter(User.email == "luca@studenti.unimore.it").first()
        cus_5_single = (
            db.query(PitchConfig)
            .filter(PitchConfig.label == "Campo Calcetto B (Calcio a 5)")
            .first()
        )
        if player_1 is not None and cus_5_single is not None:
            slot = _find_next_available_slot(db, cus_5_single, tomorrow_20)
            if slot is not None:
                slot_start, slot_end = slot
                db.add(
                    Booking(
                        pitch_config_id=cus_5_single.id,
                        organizer_id=player_1.id,
                        start_time=slot_start,
                        end_time=slot_end,
                        status=BookingStatus.CONFIRMED,
                        open_lobby=True,
                        missing_players=2,
                        needed_position=NeededPosition.PORTIERE,
                        needed_roles="1 Portiere, 1 Difensore",
                        skill_level="INTERMEDIO",
                        price_per_player=5.0,
                        notes="Partita tra studenti Ingegneria Unimore, livello amatoriale!",
                    )
                )
                changed = True

    has_future_pending = (
        db.query(Booking)
        .filter(
            Booking.status == BookingStatus.PENDING_APPROVAL,
            Booking.end_time >= now_utc,
        )
        .first()
        is not None
    )
    if not has_future_pending:
        player_2 = db.query(User).filter(User.email == "matteo@studenti.unimore.it").first()
        cus_7_nord = (
            db.query(PitchConfig)
            .filter(PitchConfig.label == "Campo Centrale A — Metà Nord (Calcio a 7)")
            .first()
        )
        if player_2 is not None and cus_7_nord is not None:
            slot = _find_next_available_slot(db, cus_7_nord, tomorrow_20 + timedelta(days=1))
            if slot is not None:
                slot_start, slot_end = slot
                db.add(
                    Booking(
                        pitch_config_id=cus_7_nord.id,
                        organizer_id=player_2.id,
                        start_time=slot_start,
                        end_time=slot_end,
                        status=BookingStatus.PENDING_APPROVAL,
                        open_lobby=False,
                        missing_players=0,
                        notes="Richiesta divisione campo a 7 Metà Nord per torneo dipartimento",
                    )
                )
                changed = True

    return changed


def run_seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).first() is not None:
            if ensure_fresh_demo_bookings(db):
                db.commit()
                print("Dati demo futuri aggiornati (bacheca/richiesta divisione).")
            else:
                print("Database già popolato: nessuna modifica eseguita.")
            return

        demo_pw = hash_password("pitchpulse123")

        admin = User(
            email="admin@pitchpulse.it",
            password_hash=demo_pw,
            full_name="Admin Piattaforma",
            role=UserRole.PLATFORM_ADMIN,
        )
        manager_cus = User(
            email="gestore.cus@pitchpulse.it",
            password_hash=demo_pw,
            full_name="Marco Bellini (CUS Modena)",
            role=UserRole.CENTER_MANAGER,
        )
        manager_poli = User(
            email="gestore.polisportive@pitchpulse.it",
            password_hash=demo_pw,
            full_name="Giulia Ferri (Polisportive Modena)",
            role=UserRole.CENTER_MANAGER,
        )
        player_1 = User(
            email="luca@studenti.unimore.it",
            password_hash=demo_pw,
            full_name="Luca Pedrazzi",
            role=UserRole.PLAYER,
            preferred_position=PlayerPosition.CENTROCAMPISTA,
            city="Modena",
            notify_open_matches=True,
        )
        player_2 = User(
            email="matteo@studenti.unimore.it",
            password_hash=demo_pw,
            full_name="Matteo Rossi",
            role=UserRole.PLAYER,
            preferred_position=PlayerPosition.PORTIERE,
            city="Modena",
            notify_open_matches=True,
        )
        db.add_all([admin, manager_cus, manager_poli, player_1, player_2])
        db.flush()

        # 1. CUS Modena (approvato, con campo a 11 modulare in 3 configurazioni)
        cus = Center(
            manager_id=manager_cus.id,
            name="CUS Modena (Demo)",
            city="Modena",
            address="Via Giuseppe Campi, 232 - 41125 Modena",
            latitude=44.6295,
            longitude=10.9482,
            partnership_status=PartnershipStatus.APPROVED,
        )
        # 2. Polisportiva Saliceta San Giuliano (approvato, con campo a 5 coperto + campo a 11/7/9)
        saliceta = Center(
            manager_id=manager_poli.id,
            name="Polisportiva Saliceta San Giuliano (Demo)",
            city="Modena",
            address="Stradello Chiesa di Saliceta San Giuliano, 52 - 41125 Modena",
            latitude=44.6147,
            longitude=10.9168,
            partnership_status=PartnershipStatus.APPROVED,
        )
        # 3. Polisportiva Morane (approvato, campi a 5 coperto e scoperto)
        morane = Center(
            manager_id=manager_poli.id,
            name="Polisportiva Morane (Demo)",
            city="Modena",
            address="Via Morane, 361 - 41125 Modena",
            latitude=44.6256,
            longitude=10.9315,
            partnership_status=PartnershipStatus.APPROVED,
        )
        # 4. Polisportiva Sacca (in attesa di approvazione Admin)
        sacca = Center(
            manager_id=manager_poli.id,
            name="Polisportiva Sacca (Demo)",
            city="Modena",
            address="Via Paltrinieri, 80 - 41122 Modena",
            latitude=44.6612,
            longitude=10.9278,
            partnership_status=PartnershipStatus.PENDING,
        )
        db.add_all([cus, saliceta, morane, sacca])
        db.flush()

        # Terreni fisici CUS Modena
        cus_11 = PhysicalPitch(
            center_id=cus.id,
            name="Campo Centrale A (Modulare)",
            surface_type=SurfaceType.SYNTHETIC,
            is_covered=False,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        cus_5 = PhysicalPitch(
            center_id=cus.id,
            name="Campo Calcetto B",
            surface_type=SurfaceType.SYNTHETIC,
            is_covered=False,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        # Terreni fisici Saliceta
        sal_11 = PhysicalPitch(
            center_id=saliceta.id,
            name="Campo Principale Saliceta (Modulare)",
            surface_type=SurfaceType.NATURAL,
            is_covered=False,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        sal_5_cov = PhysicalPitch(
            center_id=saliceta.id,
            name="Tensostruttura Calcio a 5",
            surface_type=SurfaceType.INDOOR,
            is_covered=True,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        # Terreni fisici Morane
        mor_5_cov = PhysicalPitch(
            center_id=morane.id,
            name="Campo 5 Coperto Morane",
            surface_type=SurfaceType.SYNTHETIC,
            is_covered=True,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        mor_5_open = PhysicalPitch(
            center_id=morane.id,
            name="Campo 5 Scoperto Morane",
            surface_type=SurfaceType.SYNTHETIC,
            is_covered=False,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        # Terreno fisico Sacca
        sacca_7 = PhysicalPitch(
            center_id=sacca.id,
            name="Campo a 7 Sacca",
            surface_type=SurfaceType.SYNTHETIC,
            is_covered=False,
            has_lighting=True,
            status=PitchStatus.ACTIVE,
        )
        db.add_all([cus_11, cus_5, sal_11, sal_5_cov, mor_5_cov, mor_5_open, sacca_7])
        db.flush()

        # Configurazioni prenotabili (con intervalli [0..100] per i campi modulari)
        cus_full_11 = PitchConfig(
            physical_pitch_id=cus_11.id,
            label="Campo Centrale A — Intero a 11",
            format=11,
            split_group=SplitGroup.FULL_11,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=130.0,
        )
        cus_7_nord = PitchConfig(
            physical_pitch_id=cus_11.id,
            label="Campo Centrale A — Metà Nord (Calcio a 7)",
            format=7,
            split_group=SplitGroup.SPLIT_2X7,
            zone_start=0,
            zone_end=50,
            requires_approval=True,
            price_per_hour=75.0,
        )
        cus_7_sud = PitchConfig(
            physical_pitch_id=cus_11.id,
            label="Campo Centrale A — Metà Sud (Calcio a 7)",
            format=7,
            split_group=SplitGroup.SPLIT_2X7,
            zone_start=50,
            zone_end=100,
            requires_approval=True,
            price_per_hour=75.0,
        )
        cus_5_a = PitchConfig(
            physical_pitch_id=cus_11.id,
            label="Campo Centrale A — Settore A (Calcio a 5)",
            format=5,
            split_group=SplitGroup.SPLIT_3X5,
            zone_start=0,
            zone_end=33,
            requires_approval=True,
            price_per_hour=55.0,
        )
        cus_5_b = PitchConfig(
            physical_pitch_id=cus_11.id,
            label="Campo Centrale A — Settore B (Calcio a 5)",
            format=5,
            split_group=SplitGroup.SPLIT_3X5,
            zone_start=33,
            zone_end=66,
            requires_approval=True,
            price_per_hour=55.0,
        )
        cus_5_c = PitchConfig(
            physical_pitch_id=cus_11.id,
            label="Campo Centrale A — Settore C (Calcio a 5)",
            format=5,
            split_group=SplitGroup.SPLIT_3X5,
            zone_start=66,
            zone_end=100,
            requires_approval=True,
            price_per_hour=55.0,
        )
        cus_5_single = PitchConfig(
            physical_pitch_id=cus_5.id,
            label="Campo Calcetto B (Calcio a 5)",
            format=5,
            split_group=SplitGroup.SINGLE_5,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=50.0,
        )
        sal_full_11 = PitchConfig(
            physical_pitch_id=sal_11.id,
            label="Saliceta Principale — Intero a 11",
            format=11,
            split_group=SplitGroup.FULL_11,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=120.0,
        )
        sal_9_nord = PitchConfig(
            physical_pitch_id=sal_11.id,
            label="Saliceta — Metà Nord (Calcio a 9)",
            format=9,
            split_group=SplitGroup.SPLIT_2X9,
            zone_start=0,
            zone_end=50,
            requires_approval=True,
            price_per_hour=85.0,
        )
        sal_9_sud = PitchConfig(
            physical_pitch_id=sal_11.id,
            label="Saliceta — Metà Sud (Calcio a 9)",
            format=9,
            split_group=SplitGroup.SPLIT_2X9,
            zone_start=50,
            zone_end=100,
            requires_approval=True,
            price_per_hour=85.0,
        )
        sal_5_indoor = PitchConfig(
            physical_pitch_id=sal_5_cov.id,
            label="Tensostruttura Calcio a 5 (Coperto)",
            format=5,
            split_group=SplitGroup.SINGLE_5,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=60.0,
        )
        mor_5_c = PitchConfig(
            physical_pitch_id=mor_5_cov.id,
            label="Morane 5 Coperto",
            format=5,
            split_group=SplitGroup.SINGLE_5,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=60.0,
        )
        mor_5_o = PitchConfig(
            physical_pitch_id=mor_5_open.id,
            label="Morane 5 Scoperto",
            format=5,
            split_group=SplitGroup.SINGLE_5,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=48.0,
        )
        sacca_7_cfg = PitchConfig(
            physical_pitch_id=sacca_7.id,
            label="Campo a 7 Sacca",
            format=7,
            split_group=SplitGroup.SINGLE_7,
            zone_start=0,
            zone_end=100,
            requires_approval=False,
            price_per_hour=70.0,
        )
        db.add_all(
            [
                cus_full_11,
                cus_7_nord,
                cus_7_sud,
                cus_5_a,
                cus_5_b,
                cus_5_c,
                cus_5_single,
                sal_full_11,
                sal_9_nord,
                sal_9_sud,
                sal_5_indoor,
                mor_5_c,
                mor_5_o,
                sacca_7_cfg,
            ]
        )
        db.flush()

        # Prenotazione di esempio con Bacheca "Manca il Decimo" attiva
        tomorrow_20 = datetime.now(timezone.utc).replace(
            hour=20, minute=0, second=0, microsecond=0
        ) + timedelta(days=1)
        lobby_booking = Booking(
            pitch_config_id=cus_5_single.id,
            organizer_id=player_1.id,
            start_time=tomorrow_20,
            end_time=tomorrow_20 + timedelta(hours=1),
            status=BookingStatus.CONFIRMED,
            open_lobby=True,
            missing_players=2,
            needed_position=NeededPosition.PORTIERE,
            needed_roles="1 Portiere, 1 Difensore",
            skill_level="INTERMEDIO",
            price_per_player=5.0,
            notes="Partita tra studenti Ingegneria Unimore, livello amatoriale!",
        )
        # Richiesta di divisione in attesa di approvazione del gestore CUS
        pending_split = Booking(
            pitch_config_id=cus_7_nord.id,
            organizer_id=player_2.id,
            start_time=tomorrow_20 + timedelta(days=1),
            end_time=tomorrow_20 + timedelta(days=1, hours=1),
            status=BookingStatus.PENDING_APPROVAL,
            open_lobby=False,
            missing_players=0,
            notes="Richiesta divisione campo a 7 Metà Nord per torneo dipartimento",
        )
        db.add_all([lobby_booking, pending_split])

        # Ticket guasto di esempio su Campo B CUS
        sample_ticket = MaintenanceTicket(
            physical_pitch_id=cus_5.id,
            reporter_id=player_1.id,
            category=TicketCategory.NETS,
            severity=TicketSeverity.LOW,
            status=TicketStatus.OPEN,
            title="Rete porta lato Est leggermente scucita",
            description="Segnalazione preventiva: la rete ha un piccolo strappo in basso a destra, campo comunque giocabile.",
            coord_x=94.0,
            coord_y=56.0,
        )
        sample_notif = Notification(
            user_id=manager_cus.id,
            type=NotificationType.SPLIT_REQUESTED,
            message="Matteo Rossi ha richiesto la divisione Campo Centrale A — Metà Nord (Calcio a 7).",
        )
        db.add_all([sample_ticket, sample_notif])

        db.commit()
        print("Seed completato con successo: 4 centri su Modena, utenti, configurazioni e dati demo creati!")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
