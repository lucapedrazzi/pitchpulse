"""Test unitari puri (senza DB) sulla logica di dominio, Observer Pattern e schemi Pydantic."""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.models.enums import BookingStatus, NeededPosition, SplitGroup, TicketSeverity
from app.schemas.auth import UserRegister
from app.schemas.booking import BookingCreate, BookingOut
from app.schemas.center import PitchConfigCreate
from app.services.conflict_engine import ensure_utc, is_night_slot, zones_overlap
from app.services.match_observer import LobbyOpenedEvent, MatchEventPublisher, MatchObserver
from app.services.notifier import NotificationChannel, NotificationDispatcher
from app.services.pitch_factory import PitchLayoutFactory
from app.services.ticket_strategies import get_ticket_impact_strategy
from app.services.weather_service import describe_wmo_code


def test_zones_overlap_modular_pitches():
    # Campo intero [0, 100] sovrapposto a Metà Nord [0, 50]
    assert zones_overlap(0, 100, 0, 50) is True
    # Metà Nord [0, 50] e Metà Sud [50, 100] adiacenti NON si sovrappongono
    assert zones_overlap(0, 50, 50, 100) is False
    # I 3 settori da calcetto [0, 33], [33, 66], [66, 100] sono disgiunti tra loro
    assert zones_overlap(0, 33, 33, 66) is False
    assert zones_overlap(33, 66, 66, 100) is False
    # Settore centrale [33, 66] si sovrappone sia a Metà Nord [0, 50] sia a Metà Sud [50, 100]
    assert zones_overlap(33, 66, 0, 50) is True
    assert zones_overlap(33, 66, 50, 100) is True


def test_is_night_slot_and_ensure_utc():
    naive_day = datetime(2026, 12, 10, 15, 0)
    normalized = ensure_utc(naive_day)
    assert normalized.tzinfo == timezone.utc

    # Fascia diurna 15:00-16:00 -> False
    assert is_night_slot(datetime(2026, 12, 10, 15, 0), datetime(2026, 12, 10, 16, 0)) is False
    # Esattamente fino alle 18:00 -> False
    assert is_night_slot(datetime(2026, 12, 10, 17, 0), datetime(2026, 12, 10, 18, 0)) is False
    # Sfora oltre le 18:00 -> True
    assert is_night_slot(datetime(2026, 12, 10, 17, 30), datetime(2026, 12, 10, 18, 30)) is True
    # Fascia serale 20:00-21:00 -> True
    assert is_night_slot(datetime(2026, 12, 10, 20, 0), datetime(2026, 12, 10, 21, 0)) is True


def test_describe_wmo_code():
    assert describe_wmo_code(0) == "Sereno"
    assert describe_wmo_code(2) == "Parzialmente nuvoloso"
    assert describe_wmo_code(63) == "Pioggia"
    assert describe_wmo_code(95) == "Temporale"
    assert describe_wmo_code(999) == "Variabile"


def test_match_event_publisher_observer_pattern():
    received_a: list[int] = []
    received_b: list[int] = []

    class ObserverA(MatchObserver):
        async def update(self, event: LobbyOpenedEvent, db) -> None:
            received_a.append(event.booking_id)

    class ObserverB(MatchObserver):
        async def update(self, event: LobbyOpenedEvent, db) -> None:
            received_b.append(event.booking_id)

    publisher = MatchEventPublisher()
    obs_a = ObserverA()
    obs_b = ObserverB()
    publisher.attach(obs_a)
    publisher.attach(obs_b)

    event = LobbyOpenedEvent(
        booking_id=42,
        organizer_id=1,
        center_name="CUS Modena (Demo)",
        center_city="Modena",
        pitch_label="Campo Calcetto B",
        pitch_format=5,
        start_time=datetime(2026, 12, 10, 20, 0, tzinfo=timezone.utc),
        missing_players=1,
        needed_position=NeededPosition.PORTIERE,
    )
    asyncio.run(publisher.notify(event, db=None))
    assert received_a == [42]
    assert received_b == [42]

    # Dopo detach(obs_b), solo obs_a deve ricevere l'evento successivo
    publisher.detach(obs_b)
    event_2 = LobbyOpenedEvent(
        booking_id=99,
        organizer_id=1,
        center_name="CUS Modena (Demo)",
        center_city="Modena",
        pitch_label="Campo Calcetto B",
        pitch_format=5,
        start_time=datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc),
        missing_players=1,
        needed_position=NeededPosition.PORTIERE,
    )
    asyncio.run(publisher.notify(event_2, db=None))
    assert received_a == [42, 99]
    assert received_b == [42]


def test_schema_validations_and_utc_serialization():
    # Formato campo non ammesso (6)
    with pytest.raises(ValidationError):
        PitchConfigCreate(
            label="Campo strano",
            format=6,
            split_group=SplitGroup.SINGLE_5,
            zone_start=0,
            zone_end=100,
            price_per_hour=50.0,
        )

    # Intervallo spaziale non valido (zone_start >= zone_end)
    with pytest.raises(ValidationError):
        PitchConfigCreate(
            label="Campo invertito",
            format=7,
            split_group=SplitGroup.SPLIT_2X7,
            zone_start=60,
            zone_end=50,
            price_per_hour=70.0,
        )

    # Stringa di soli spazi rifiutata dopo str_strip_whitespace
    with pytest.raises(ValidationError):
        UserRegister(
            email="test@unimore.it",
            password="password123",
            full_name="   ",
        )

    # Lobby aperta con 0 giocatori mancanti rifiutata
    with pytest.raises(ValidationError):
        BookingCreate(
            pitch_config_id=1,
            start_time=datetime(2026, 12, 10, 20, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc),
            open_lobby=True,
            missing_players=0,
        )

    # BookingOut serializza sempre un offset UTC esplicito (+00:00 / Z) anche da datetime naive
    out = BookingOut(
        id=1,
        pitch_config_id=1,
        pitch_config_label="Campo Calcetto B",
        pitch_format=5,
        split_group=SplitGroup.SINGLE_5,
        physical_pitch_id=1,
        physical_pitch_name="Campo B",
        center_id=1,
        center_name="CUS Modena (Demo)",
        organizer_id=1,
        organizer_name="Luca Pedrazzi",
        start_time=datetime(2026, 12, 10, 20, 0),
        end_time=datetime(2026, 12, 10, 21, 0),
        status=BookingStatus.CONFIRMED,
        open_lobby=True,
        missing_players=1,
        needed_position=NeededPosition.PORTIERE,
        needed_roles="1 Portiere",
        price_per_player=5.0,
        notes=None,
        created_at=datetime(2026, 12, 3, 12, 0),
        participants=[],
    )
    dumped = out.model_dump(mode="json")
    assert dumped["start_time"].endswith("+00:00") or dumped["start_time"].endswith("Z")
    assert dumped["end_time"].endswith("+00:00") or dumped["end_time"].endswith("Z")


def test_ticket_impact_strategies():
    cfg_nord = SimpleNamespace(zone_start=0, zone_end=50)
    cfg_sud = SimpleNamespace(zone_start=50, zone_end=100)

    low_ticket = SimpleNamespace(title="Rete scucita", coord_x=20.0)
    assert get_ticket_impact_strategy(TicketSeverity.LOW).affects_slot(low_ticket, cfg_nord, True) == (False, None)

    night_ticket = SimpleNamespace(title="Faro guasto", coord_x=10.0)
    assert get_ticket_impact_strategy(TicketSeverity.NIGHT_BLOCK).affects_slot(night_ticket, cfg_nord, False) == (False, None)
    blocked_night, msg_night = get_ticket_impact_strategy(TicketSeverity.NIGHT_BLOCK).affects_slot(night_ticket, cfg_nord, True)
    assert blocked_night is True and "Faro guasto" in msg_night

    sector_ticket = SimpleNamespace(title="Buca area Nord", coord_x=20.0)
    blocked_nord, _ = get_ticket_impact_strategy(TicketSeverity.SECTOR_BLOCK).affects_slot(sector_ticket, cfg_nord, False)
    blocked_sud, _ = get_ticket_impact_strategy(TicketSeverity.SECTOR_BLOCK).affects_slot(sector_ticket, cfg_sud, False)
    assert blocked_nord is True
    assert blocked_sud is False

    total_ticket = SimpleNamespace(title="Allagamento", coord_x=50.0)
    assert get_ticket_impact_strategy(TicketSeverity.TOTAL_BLOCK).affects_slot(total_ticket, cfg_sud, False)[0] is True


def test_pitch_layout_factory():
    full = PitchLayoutFactory.build_configs(1, "Campo Centrale", SplitGroup.FULL_11, 130.0)
    assert len(full) == 1
    assert full[0].format == 11
    assert (full[0].zone_start, full[0].zone_end) == (0, 100)
    assert full[0].requires_approval is False

    split_2x7 = PitchLayoutFactory.build_configs(1, "Campo Centrale", SplitGroup.SPLIT_2X7, 75.0)
    assert len(split_2x7) == 2
    assert [(c.zone_start, c.zone_end) for c in split_2x7] == [(0, 50), (50, 100)]
    assert all(c.requires_approval and c.format == 7 for c in split_2x7)

    split_3x5 = PitchLayoutFactory.build_configs(1, "Campo Centrale", SplitGroup.SPLIT_3X5, 55.0)
    assert len(split_3x5) == 3
    assert [(c.zone_start, c.zone_end) for c in split_3x5] == [(0, 33), (33, 66), (66, 100)]
    assert all(c.requires_approval and c.format == 5 for c in split_3x5)


def test_notification_dispatcher_channels():
    delivered: list[str] = []

    class DummyChannelA(NotificationChannel):
        async def send(self, notification, recipient) -> None:
            delivered.append(f"A:{notification.message}")

    class DummyChannelB(NotificationChannel):
        async def send(self, notification, recipient) -> None:
            delivered.append(f"B:{recipient.full_name}")

    dispatcher = NotificationDispatcher()
    dispatcher.register(DummyChannelA())
    dispatcher.register(DummyChannelB())

    notif = SimpleNamespace(message="Test alert")
    user = SimpleNamespace(full_name="Matteo Rossi")
    asyncio.run(dispatcher.dispatch(notif, user))

    assert delivered == ["A:Test alert", "B:Matteo Rossi"]


def test_google_auth_request_schema_validation():
    from app.schemas.auth import GoogleAuthRequest

    valid = GoogleAuthRequest(credential="a" * 32, city="  Modena  ")
    assert valid.city == "Modena"
    assert valid.role.value == "PLAYER"
    assert valid.mode == "login"

    reg = GoogleAuthRequest(credential="a" * 32, mode="register")
    assert reg.mode == "register"

    with pytest.raises(ValidationError):
        GoogleAuthRequest(credential="short")

    with pytest.raises(ValidationError):
        GoogleAuthRequest(credential="a" * 32, mode="invalid")


def test_user_profile_update_validation():
    from app.schemas.auth import UserPreferencesUpdate

    valid = UserPreferencesUpdate(
        full_name="  Luca Pedrazzi  ",
        age=24,
        city="  Modena  ",
        preferred_play_time="Sera (19:00–23:00)",
        preferred_play_days="Weekend",
    )
    assert valid.full_name == "Luca Pedrazzi"
    assert valid.age == 24
    assert valid.city == "Modena"
    assert valid.preferred_play_days == "Weekend"

    cleared_age = UserPreferencesUpdate(age=None)
    assert cleared_age.age is None

    with pytest.raises(ValidationError):
        UserPreferencesUpdate(age=5)

    with pytest.raises(ValidationError):
        UserPreferencesUpdate(age=120)


def test_update_schemas_reject_explicit_null_for_non_nullable_fields():
    from app.schemas.booking import BookingUpdate
    from app.schemas.center import CenterUpdate, PhysicalPitchUpdate, PitchConfigUpdate
    from app.schemas.ticket import TicketUpdate

    # Campi nullable su BookingUpdate devono accettare None esplicito (cancellazione)
    valid_booking_upd = BookingUpdate(notes=None, needed_roles=None, price_per_player=None)
    assert valid_booking_upd.notes is None

    # Campi non annullabili su BookingUpdate devono rifiutare None esplicito
    for bad_payload in (
        {"open_lobby": None},
        {"missing_players": None},
        {"needed_position": None},
    ):
        with pytest.raises(ValidationError):
            BookingUpdate(**bad_payload)

    with pytest.raises(ValidationError):
        CenterUpdate(name=None)
    with pytest.raises(ValidationError):
        PhysicalPitchUpdate(status=None)
    with pytest.raises(ValidationError):
        PitchConfigUpdate(price_per_hour=None)
    with pytest.raises(ValidationError):
        TicketUpdate(severity=None)


def test_user_center_notification_out_utc_serialization():
    from app.models.enums import NotificationType, PartnershipStatus, PlayerPosition, UserRole
    from app.schemas.auth import UserOut
    from app.schemas.center import CenterOut
    from app.schemas.notification import NotificationOut

    naive = datetime(2026, 12, 4, 15, 30)

    user_dump = UserOut(
        id=1,
        email="luca@studenti.unimore.it",
        full_name="Luca Pedrazzi",
        role=UserRole.PLAYER,
        preferred_position=PlayerPosition.CENTROCAMPISTA,
        city="Modena",
        notify_open_matches=True,
        telegram_chat_id=None,
        created_at=naive,
    ).model_dump(mode="json")
    assert user_dump["created_at"].endswith("+00:00")

    center_dump = CenterOut(
        id=1,
        manager_id=2,
        name="CUS Modena (Demo)",
        city="Modena",
        address="Via Campi 161",
        latitude=44.629,
        longitude=10.949,
        partnership_status=PartnershipStatus.APPROVED,
        created_at=naive,
        physical_pitches=[],
    ).model_dump(mode="json")
    assert center_dump["created_at"].endswith("+00:00")

    notif_dump = NotificationOut(
        id=1,
        type=NotificationType.PLAYER_JOINED,
        message="Test",
        is_read=False,
        created_at=naive,
    ).model_dump(mode="json")
    assert notif_dump["created_at"].endswith("+00:00")
