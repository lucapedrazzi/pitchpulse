"""Test di integrazione HTTP sugli endpoint reali tramite FastAPI TestClient e SQLite in-memory."""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.center import Center, PhysicalPitch, PitchConfig
from app.models.enums import (
    PartnershipStatus,
    PitchStatus,
    PlayerPosition,
    SplitGroup,
    SurfaceType,
    UserRole,
)
from app.models.user import User
from app.routers.tickets import UPLOAD_DIR
from app.schemas.booking import BookingCreate
from app.schemas.center import PitchPresetApply
from app.security import create_access_token, create_refresh_token, hash_password
from app.services.booking_service import BookingService
from app.services.center_service import CenterService
from app.services.exceptions import ConflictError, SlotConflictError
from app.services.rate_limiter import auth_rate_limiter


class ApiIntegrationTestCase(unittest.TestCase):
    """Suite end-to-end HTTP su auth, cookie HttpOnly, rate limit, service layer e upload."""

    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionTesting = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )

        def override_get_db():
            db = self.SessionTesting()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        seed_db = self.SessionTesting()
        try:
            player = User(
                email="luca@test.it",
                password_hash=hash_password("pitchpulse123"),
                full_name="Luca Bianchi",
                role=UserRole.PLAYER,
                preferred_position=PlayerPosition.PORTIERE,
                city="Modena",
                notify_open_matches=True,
            )
            other_player = User(
                email="marco@test.it",
                password_hash=hash_password("pitchpulse123"),
                full_name="Marco Rossi",
                role=UserRole.PLAYER,
                preferred_position=PlayerPosition.JOLLY,
                city="Modena",
                notify_open_matches=True,
            )
            manager = User(
                email="manager@test.it",
                password_hash=hash_password("pitchpulse123"),
                full_name="Gestore CUS",
                role=UserRole.CENTER_MANAGER,
                city="Modena",
            )
            admin = User(
                email="admin@test.it",
                password_hash=hash_password("pitchpulse123"),
                full_name="Admin PitchPulse",
                role=UserRole.PLATFORM_ADMIN,
                city="Modena",
            )
            seed_db.add_all([player, other_player, manager, admin])
            seed_db.flush()

            center = Center(
                manager_id=manager.id,
                name="CUS Modena Test",
                city="Modena",
                address="Via Giuseppe Campi, 232 - 41125 Modena",
                latitude=44.6302,
                longitude=10.9497,
                partnership_status=PartnershipStatus.APPROVED,
            )
            seed_db.add(center)
            seed_db.flush()

            pitch = PhysicalPitch(
                center_id=center.id,
                name="Campo Centrale A",
                surface_type=SurfaceType.SYNTHETIC,
                is_covered=False,
                has_lighting=True,
                status=PitchStatus.ACTIVE,
            )
            seed_db.add(pitch)
            seed_db.flush()

            cfg_full = PitchConfig(
                physical_pitch_id=pitch.id,
                label="Campo Centrale A — Intero a 11",
                format=11,
                split_group=SplitGroup.FULL_11,
                zone_start=0,
                zone_end=100,
                requires_approval=False,
                price_per_hour=130.0,
                is_active=True,
            )
            cfg_half_north = PitchConfig(
                physical_pitch_id=pitch.id,
                label="Metà Nord a 7",
                format=7,
                split_group=SplitGroup.SPLIT_2X7,
                zone_start=0,
                zone_end=50,
                requires_approval=True,
                price_per_hour=75.0,
                is_active=True,
            )
            cfg_half_south = PitchConfig(
                physical_pitch_id=pitch.id,
                label="Metà Sud a 7",
                format=7,
                split_group=SplitGroup.SPLIT_2X7,
                zone_start=50,
                zone_end=100,
                requires_approval=False,
                price_per_hour=75.0,
                is_active=True,
            )
            seed_db.add_all([cfg_full, cfg_half_north, cfg_half_south])
            seed_db.commit()

            self.player_id = player.id
            self.other_player_id = other_player.id
            self.manager_id = manager.id
            self.admin_id = admin.id
            self.center_id = center.id
            self.pitch_id = pitch.id
            self.cfg_full_id = cfg_full.id
            self.cfg_half_north_id = cfg_half_north.id
            self.cfg_half_south_id = cfg_half_south.id
        finally:
            seed_db.close()

    def tearDown(self) -> None:
        auth_rate_limiter.reset()
        self.client.cookies.clear()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def _headers(self, user_id: int, role: UserRole) -> dict[str, str]:
        token = create_access_token(user_id, role)
        return {"Authorization": f"Bearer {token}"}

    def _future_slot(self, hour: int = 19) -> tuple[str, str]:
        start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(
            hour=hour,
            minute=0,
            second=0,
            microsecond=0,
        )
        end = start + timedelta(hours=1)
        return start.isoformat(), end.isoformat()

    def test_health_endpoint(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok", "service": "pitchpulse-api"})
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("x-frame-options"), "SAMEORIGIN")
        self.assertEqual(resp.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

    def test_booking_creation_and_modular_conflict_409(self) -> None:
        start_iso, end_iso = self._future_slot(18)

        create_resp = self.client.post(
            "/api/bookings",
            headers=self._headers(self.player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        created = create_resp.json()
        self.assertEqual(created["status"], "CONFIRMED")
        self.assertEqual(created["center_address"], "Via Giuseppe Campi, 232 - 41125 Modena")
        self.assertEqual(created["center_city"], "Modena")
        self.assertTrue(
            created["start_time"].endswith("Z") or created["start_time"].endswith("+00:00")
        )

        # Configurazione sovrapposta [0..50] sullo stesso slot -> 409 Conflict
        overlap_half = self.client.post(
            "/api/bookings",
            headers=self._headers(self.other_player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_half_north_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(overlap_half.status_code, 409)

        # Stessa configurazione [0..100] sullo stesso slot -> 409 Conflict
        overlap_full = self.client.post(
            "/api/bookings",
            headers=self._headers(self.other_player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(overlap_full.status_code, 409)

        my_resp = self.client.get(
            "/api/bookings/my",
            headers=self._headers(self.player_id, UserRole.PLAYER),
        )
        self.assertEqual(my_resp.status_code, 200)
        my_list = my_resp.json()
        self.assertEqual(len(my_list), 1)
        self.assertEqual(my_list[0]["center_address"], "Via Giuseppe Campi, 232 - 41125 Modena")
        self.assertEqual(my_list[0]["center_city"], "Modena")

    def test_non_overlapping_modular_halves_and_split_approval(self) -> None:
        start_iso, end_iso = self._future_slot(16)

        south_resp = self.client.post(
            "/api/bookings",
            headers=self._headers(self.player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_half_south_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(south_resp.status_code, 201)
        self.assertEqual(south_resp.json()["status"], "CONFIRMED")

        # Metà disgiunta [0..50] con requires_approval=True -> 201 PENDING_APPROVAL
        north_resp = self.client.post(
            "/api/bookings",
            headers=self._headers(self.other_player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_half_north_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(north_resp.status_code, 201)
        self.assertEqual(north_resp.json()["status"], "PENDING_APPROVAL")

        # Campo intero [0..100] ora collide con le metà -> 409 Conflict
        full_resp = self.client.post(
            "/api/bookings",
            headers=self._headers(self.player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(full_resp.status_code, 409)

    def test_open_lobby_booking_dispatches_role_match_notification(self) -> None:
        start_iso, end_iso = self._future_slot(20)

        create_resp = self.client.post(
            "/api/bookings",
            headers=self._headers(self.other_player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_half_south_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": True,
                "missing_players": 1,
                "needed_position": "PORTIERE",
                "needed_roles": "1 Portiere",
                "price_per_player": 7.5,
            },
        )
        self.assertEqual(create_resp.status_code, 201)

        notif_resp = self.client.get(
            "/api/notifications",
            headers=self._headers(self.player_id, UserRole.PLAYER),
        )
        self.assertEqual(notif_resp.status_code, 200)
        data = notif_resp.json()
        self.assertGreaterEqual(data["unread_count"], 1)
        self.assertTrue(any(item["type"] == "MATCH_ROLE_ALERT" for item in data["items"]))

    def test_google_auth_auto_registers_on_login_and_logs_in_existing_user(self) -> None:
        mock_token_info = {
            "email": "nuovo.google@test.it",
            "email_verified": "true",
            "name": "Nuovo Utente",
            "aud": "test-google-client.apps.googleusercontent.com",
            "iss": "https://accounts.google.com",
        }
        fake_credential = "fake-google-id-token-0123456789"

        with (
            patch(
                "app.routers.auth._get_configured_google_client_id",
                return_value="test-google-client.apps.googleusercontent.com",
            ),
            patch(
                "app.routers.auth.verify_google_id_token",
                new=AsyncMock(return_value=mock_token_info),
            ),
        ):
            # Primo accesso con Google anche in modalità "login": crea l'account al volo e autentica
            first_login = self.client.post(
                "/api/auth/google",
                json={"credential": fake_credential, "mode": "login"},
            )
            self.assertEqual(first_login.status_code, 200)
            first_data = first_login.json()
            self.assertTrue(first_data["access_token"])
            self.assertEqual(first_data["user"]["email"], "nuovo.google@test.it")
            self.assertEqual(first_data["user"]["role"], "PLAYER")

            # Accesso successivo con qualsiasi mode: riusa l'utente esistente senza errori 409
            reg_existing = self.client.post(
                "/api/auth/google",
                json={"credential": fake_credential, "mode": "register"},
            )
            self.assertEqual(reg_existing.status_code, 200)
            self.assertEqual(reg_existing.json()["user"]["id"], first_data["user"]["id"])

            login_ok = self.client.post(
                "/api/auth/google",
                json={"credential": fake_credential, "mode": "login"},
            )
            self.assertEqual(login_ok.status_code, 200)
            self.assertEqual(login_ok.json()["user"]["id"], first_data["user"]["id"])

            reg_admin = self.client.post(
                "/api/auth/google",
                json={
                    "credential": fake_credential,
                    "mode": "register",
                    "role": "PLATFORM_ADMIN",
                },
            )
            self.assertEqual(reg_admin.status_code, 403)

    def test_rbac_forbidden_403_and_admin_self_register_blocked(self) -> None:
        self_admin = self.client.post(
            "/api/auth/register",
            json={
                "email": "attacker@test.it",
                "password": "password123",
                "full_name": "Attacker",
                "role": "PLATFORM_ADMIN",
                "city": "Modena",
            },
        )
        self.assertEqual(self_admin.status_code, 403)

        player_headers = self._headers(self.player_id, UserRole.PLAYER)
        manager_headers = self._headers(self.manager_id, UserRole.CENTER_MANAGER)
        admin_headers = self._headers(self.admin_id, UserRole.PLATFORM_ADMIN)

        self.assertEqual(self.client.get("/api/centers/admin/all", headers=player_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/centers/admin/all", headers=manager_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/centers/admin/all", headers=admin_headers).status_code, 200)

        self.assertEqual(self.client.get("/api/centers/my", headers=player_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/centers/my", headers=manager_headers).status_code, 200)

        self.assertEqual(self.client.get("/api/bookings/pending-splits", headers=player_headers).status_code, 403)
        self.assertEqual(self.client.get("/api/bookings/pending-splits", headers=manager_headers).status_code, 200)

        create_center_forbidden = self.client.post(
            "/api/centers",
            headers=player_headers,
            json={
                "name": "Centro Abusivo",
                "city": "Modena",
                "address": "Via Emilia Centro, 10 - Modena",
                "latitude": 44.6471,
                "longitude": 10.9252,
            },
        )
        self.assertEqual(create_center_forbidden.status_code, 403)

        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_patch_me_preferences_persists_and_clears_optional_fields(self) -> None:
        player_headers = self._headers(self.player_id, UserRole.PLAYER)

        patch_resp = self.client.patch(
            "/api/auth/me/preferences",
            headers=player_headers,
            json={
                "full_name": "Luca Rossi",
                "age": 24,
                "preferred_position": "ATTACCANTE",
                "city": "Carpi",
                "preferred_play_time": "Sera",
                "preferred_play_days": "Weekend",
                "notify_open_matches": False,
            },
        )
        self.assertEqual(patch_resp.status_code, 200)
        updated = patch_resp.json()
        self.assertEqual(updated["full_name"], "Luca Rossi")
        self.assertEqual(updated["age"], 24)
        self.assertEqual(updated["preferred_position"], "ATTACCANTE")
        self.assertEqual(updated["city"], "Carpi")
        self.assertEqual(updated["preferred_play_time"], "Sera")
        self.assertEqual(updated["preferred_play_days"], "Weekend")
        self.assertFalse(updated["notify_open_matches"])

        me_resp = self.client.get("/api/auth/me", headers=player_headers)
        self.assertEqual(me_resp.status_code, 200)
        me_data = me_resp.json()
        self.assertEqual(me_data["full_name"], "Luca Rossi")
        self.assertEqual(me_data["age"], 24)
        self.assertEqual(me_data["preferred_play_days"], "Weekend")

        clear_resp = self.client.patch(
            "/api/auth/me/preferences",
            headers=player_headers,
            json={
                "age": None,
                "preferred_play_time": "",
                "preferred_play_days": "",
            },
        )
        self.assertEqual(clear_resp.status_code, 200)
        cleared = clear_resp.json()
        self.assertIsNone(cleared["age"])
        self.assertIsNone(cleared["preferred_play_time"])
        self.assertIsNone(cleared["preferred_play_days"])

        invalid_age = self.client.patch(
            "/api/auth/me/preferences",
            headers=player_headers,
            json={"age": 5},
        )
        self.assertEqual(invalid_age.status_code, 422)

    def test_httponly_cookie_session_refresh_and_logout(self) -> None:
        login_resp = self.client.post(
            "/api/auth/login-json",
            json={"email": "luca@test.it", "password": "pitchpulse123"},
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertIn("pp_access_token", login_resp.cookies)
        self.assertIn("pp_refresh_token", login_resp.cookies)

        session_resp = self.client.get("/api/auth/session")
        self.assertEqual(session_resp.status_code, 200)
        self.assertTrue(session_resp.json()["authenticated"])
        self.assertEqual(session_resp.json()["user"]["email"], "luca@test.it")

        # Refresh token passato come Bearer access token deve essere rifiutato (401)
        refresh_tok = create_refresh_token(self.player_id, UserRole.PLAYER)
        fresh_client = TestClient(app)
        reject_refresh_as_access = fresh_client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {refresh_tok}"},
        )
        self.assertEqual(reject_refresh_as_access.status_code, 401)

        refresh_resp = self.client.post("/api/auth/refresh")
        self.assertEqual(refresh_resp.status_code, 200)
        self.assertEqual(refresh_resp.json()["user"]["email"], "luca@test.it")

        logout_resp = self.client.post("/api/auth/logout")
        self.assertEqual(logout_resp.status_code, 204)

        after_logout = self.client.get("/api/auth/session")
        self.assertEqual(after_logout.status_code, 200)
        self.assertFalse(after_logout.json()["authenticated"])
        self.assertIsNone(after_logout.json()["user"])

    def test_auth_login_rate_limiting_429(self) -> None:
        for _ in range(10):
            resp = self.client.post(
                "/api/auth/login-json",
                json={"email": "luca@test.it", "password": "wrong-password"},
            )
            self.assertEqual(resp.status_code, 401)

        blocked = self.client.post(
            "/api/auth/login-json",
            json={"email": "luca@test.it", "password": "wrong-password"},
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked.headers)

    def test_ticket_upload_magic_bytes_validation(self) -> None:
        player_headers = self._headers(self.player_id, UserRole.PLAYER)
        form_data = {
            "physical_pitch_id": str(self.pitch_id),
            "category": "TURF",
            "severity": "LOW",
            "title": "Danno test zolla",
            "description": "Descrizione valida di almeno 5 caratteri",
            "coord_x": "25.5",
            "coord_y": "40.0",
        }

        fake_png = self.client.post(
            "/api/tickets",
            headers=player_headers,
            data=form_data,
            files={"photo": ("fake.png", b"not a real png payload", "image/png")},
        )
        self.assertEqual(fake_png.status_code, 400)

        saved_photo_path: Path | None = None
        try:
            real_png = self.client.post(
                "/api/tickets",
                headers=player_headers,
                data=form_data,
                files={"photo": ("valid.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png")},
            )
            self.assertEqual(real_png.status_code, 201)
            photo_url = real_png.json()["photo_url"]
            self.assertIsNotNone(photo_url)
            saved_photo_path = UPLOAD_DIR / photo_url.removeprefix("/uploads/")
            self.assertTrue(saved_photo_path.is_file())
        finally:
            if saved_photo_path is not None and saved_photo_path.is_file():
                saved_photo_path.unlink(missing_ok=True)

    def test_service_layer_raises_domain_exceptions_without_http(self) -> None:
        db = self.SessionTesting()
        try:
            player = db.get(User, self.player_id)
            manager = db.get(User, self.manager_id)
            start_iso, end_iso = self._future_slot(21)

            booking_service = BookingService(db)
            asyncio.run(
                booking_service.create_booking(
                    BookingCreate(
                        pitch_config_id=self.cfg_full_id,
                        start_time=start_iso,
                        end_time=end_iso,
                    ),
                    player,
                )
            )
            with self.assertRaises(SlotConflictError):
                asyncio.run(
                    booking_service.create_booking(
                        BookingCreate(
                            pitch_config_id=self.cfg_half_north_id,
                            start_time=start_iso,
                            end_time=end_iso,
                        ),
                        player,
                    )
                )

            center_service = CenterService(db)
            center_service.apply_layout_preset(
                self.pitch_id,
                PitchPresetApply(split_group=SplitGroup.SPLIT_3X5, price_per_hour=60.0),
                manager,
            )
            with self.assertRaises(ConflictError):
                center_service.apply_layout_preset(
                    self.pitch_id,
                    PitchPresetApply(split_group=SplitGroup.SPLIT_3X5, price_per_hour=60.0),
                    manager,
                )
        finally:
            db.close()

    def test_booking_multi_duration_90min_and_120min_and_availability(self) -> None:
        tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).replace(
            hour=17,
            minute=0,
            second=0,
            microsecond=0,
        )
        end_90m = tomorrow + timedelta(minutes=90)  # 17:00 - 18:30Z
        player_headers = self._headers(self.player_id, UserRole.PLAYER)

        resp_90m = self.client.post(
            "/api/bookings",
            headers=player_headers,
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": tomorrow.isoformat(),
                "end_time": end_90m.isoformat(),
                "open_lobby": False,
            },
        )
        self.assertEqual(resp_90m.status_code, 201)
        self.assertEqual(resp_90m.json()["status"], "CONFIRMED")

        # 18:00 - 19:00Z collide con la seconda mezz'ora (18:00 - 18:30Z) -> 409
        overlap_18 = tomorrow.replace(hour=18)
        conflict_resp = self.client.post(
            "/api/bookings",
            headers=self._headers(self.other_player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": overlap_18.isoformat(),
                "end_time": (overlap_18 + timedelta(hours=1)).isoformat(),
                "open_lobby": False,
            },
        )
        self.assertEqual(conflict_resp.status_code, 409)

        # 18:30 - 20:30Z (2h) subito dopo deve riuscire -> 201 CONFIRMED
        end_2h = end_90m + timedelta(hours=2)
        resp_2h = self.client.post(
            "/api/bookings",
            headers=self._headers(self.other_player_id, UserRole.PLAYER),
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": end_90m.isoformat(),
                "end_time": end_2h.isoformat(),
                "open_lobby": False,
            },
        )
        self.assertEqual(resp_2h.status_code, 201)
        self.assertEqual(resp_2h.json()["status"], "CONFIRMED")

        avail_resp = self.client.get(
            "/api/bookings/availability",
            params={
                "center_id": self.center_id,
                "target_date": tomorrow.date().isoformat(),
            },
        )
        self.assertEqual(avail_resp.status_code, 200)
        full_cfg = next(
            row for row in avail_resp.json() if row["pitch_config_id"] == self.cfg_full_id
        )
        status_by_hour = {
            datetime.fromisoformat(s["start_time"].replace("Z", "+00:00")).hour: s["status"]
            for s in full_cfg["slots"]
        }
        for busy_hour in (17, 18, 19, 20):
            self.assertEqual(status_by_hour[busy_hour], "UNAVAILABLE")
        self.assertEqual(status_by_hour[16], "AVAILABLE")
        self.assertEqual(status_by_hour[21], "AVAILABLE")

    def test_profile_skill_level_stats_and_lobby_level_filter(self) -> None:
        player_headers = self._headers(self.player_id, UserRole.PLAYER)
        other_headers = self._headers(self.other_player_id, UserRole.PLAYER)

        pref_resp = self.client.patch(
            "/api/auth/me/preferences",
            headers=player_headers,
            json={"skill_level": "INTERMEDIO"},
        )
        self.assertEqual(pref_resp.status_code, 200)
        self.assertEqual(pref_resp.json()["skill_level"], "INTERMEDIO")
        self.assertEqual(
            self.client.get("/api/auth/me", headers=player_headers).json()["skill_level"],
            "INTERMEDIO",
        )

        slot_1_start, slot_1_end = self._future_slot(18)
        slot_2_start, slot_2_end = self._future_slot(20)

        b1 = self.client.post(
            "/api/bookings",
            headers=player_headers,
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": slot_1_start,
                "end_time": slot_1_end,
                "open_lobby": True,
                "missing_players": 2,
                "needed_position": "PORTIERE",
                "skill_level": "INTERMEDIO",
                "price_per_player": 8.0,
            },
        )
        self.assertEqual(b1.status_code, 201)
        self.assertEqual(b1.json()["skill_level"], "INTERMEDIO")

        b2 = self.client.post(
            "/api/bookings",
            headers=other_headers,
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": slot_2_start,
                "end_time": slot_2_end,
                "open_lobby": True,
                "missing_players": 1,
                "needed_position": "ATTACCANTE",
                "skill_level": "COMPETITIVO",
                "price_per_player": 10.0,
            },
        )
        self.assertEqual(b2.status_code, 201)

        filtered = self.client.get("/api/bookings/lobby", params={"skill_level": "INTERMEDIO"})
        self.assertEqual(filtered.status_code, 200)
        lobby_items = filtered.json()
        self.assertEqual(len(lobby_items), 1)
        self.assertEqual(lobby_items[0]["id"], b1.json()["id"])

        # other_player si unisce alla partita di player -> player vede stats aggiornate
        join_resp = self.client.post(
            f"/api/bookings/{b1.json()['id']}/join",
            headers=other_headers,
            json={"chosen_role": "Portiere"},
        )
        self.assertEqual(join_resp.status_code, 200)

        stats_player = self.client.get("/api/auth/me/stats", headers=player_headers)
        self.assertEqual(stats_player.status_code, 200)
        self.assertEqual(stats_player.json()["bookings_organized"], 1)
        self.assertEqual(stats_player.json()["lobby_matches"], 1)
        self.assertEqual(stats_player.json()["average_share"], 8.0)

        stats_other = self.client.get("/api/auth/me/stats", headers=other_headers)
        self.assertEqual(stats_other.status_code, 200)
        self.assertEqual(stats_other.json()["bookings_organized"], 1)
        self.assertEqual(stats_other.json()["lobby_matches"], 2)
        self.assertEqual(stats_other.json()["average_share"], 9.0)

    def test_slot_alert_observer_notifies_when_slot_freed(self) -> None:
        player_headers = self._headers(self.player_id, UserRole.PLAYER)
        other_headers = self._headers(self.other_player_id, UserRole.PLAYER)
        start_iso, end_iso = self._future_slot(19)
        free_start, free_end = self._future_slot(16)

        created = self.client.post(
            "/api/bookings",
            headers=player_headers,
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": start_iso,
                "end_time": end_iso,
                "open_lobby": False,
            },
        )
        self.assertEqual(created.status_code, 201)
        booking_id = created.json()["id"]

        # Centro non approvato (PENDING) -> POST /api/bookings/alerts restituisce 404
        pending_db = self.SessionTesting()
        try:
            pending_center = Center(
                manager_id=self.manager_id,
                name="Centro Pendente",
                city="Modena",
                address="Via Emilia Est 1",
                latitude=44.64,
                longitude=10.95,
                partnership_status=PartnershipStatus.PENDING,
            )
            pending_db.add(pending_center)
            pending_db.flush()
            pending_pitch = PhysicalPitch(
                center_id=pending_center.id,
                name="Campo Pendente",
                surface_type=SurfaceType.SYNTHETIC,
                is_covered=False,
                has_lighting=True,
                status=PitchStatus.ACTIVE,
            )
            pending_db.add(pending_pitch)
            pending_db.flush()
            pending_cfg = PitchConfig(
                physical_pitch_id=pending_pitch.id,
                label="Campo Pendente 5",
                format=5,
                split_group=SplitGroup.SINGLE_5,
                zone_start=0,
                zone_end=100,
                requires_approval=False,
                price_per_hour=50.0,
                is_active=True,
            )
            pending_db.add(pending_cfg)
            pending_db.commit()
            pending_cfg_id = pending_cfg.id
        finally:
            pending_db.close()

        pending_alert = self.client.post(
            "/api/bookings/alerts",
            headers=other_headers,
            json={
                "pitch_config_id": pending_cfg_id,
                "start_time": start_iso,
                "end_time": end_iso,
            },
        )
        self.assertEqual(pending_alert.status_code, 404)

        # Slot già libero -> 409 Conflict
        free_alert = self.client.post(
            "/api/bookings/alerts",
            headers=other_headers,
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": free_start,
                "end_time": free_end,
            },
        )
        self.assertEqual(free_alert.status_code, 409)

        # Slot occupato -> 201 Created + visibile in GET /api/bookings/alerts
        alert_resp = self.client.post(
            "/api/bookings/alerts",
            headers=other_headers,
            json={
                "pitch_config_id": self.cfg_full_id,
                "start_time": start_iso,
                "end_time": end_iso,
            },
        )
        self.assertEqual(alert_resp.status_code, 201)
        alert_data = alert_resp.json()
        self.assertTrue(alert_data["is_active"])

        active_list = self.client.get(
            "/api/bookings/alerts",
            headers=other_headers,
            params={"center_id": self.center_id},
        )
        self.assertEqual(active_list.status_code, 200)
        self.assertEqual(len(active_list.json()), 1)

        # player annulla la prenotazione -> SlotEventPublisher notifica other_player (SLOT_FREED)
        cancel_resp = self.client.delete(
            f"/api/bookings/{booking_id}",
            headers=player_headers,
        )
        self.assertEqual(cancel_resp.status_code, 204)

        notif_resp = self.client.get("/api/notifications", headers=other_headers)
        self.assertEqual(notif_resp.status_code, 200)
        notif_data = notif_resp.json()
        self.assertGreaterEqual(notif_data["unread_count"], 1)
        self.assertTrue(any(item["type"] == "SLOT_FREED" for item in notif_data["items"]))

        after_list = self.client.get("/api/bookings/alerts", headers=other_headers)
        self.assertEqual(after_list.status_code, 200)
        self.assertEqual(after_list.json(), [])

    def test_weather_next_24h_mode_returns_rolling_window(self) -> None:
        from app.services import weather_service

        weather_service._weather_cache.clear()
        start_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        day_start = start_utc.replace(hour=0)
        all_times = [
            (day_start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00")
            for h in range(48)
        ]

        class FakeResponse:
            status_code = 200

            def json(self):
                return {
                    "hourly": {
                        "time": all_times,
                        "temperature_2m": [12.0 + (i % 8) for i in range(48)],
                        "precipitation_probability": [0] * 48,
                        "weather_code": [0] * 48,
                    }
                }

        with patch("app.services.weather_service.httpx.AsyncClient.get", new=AsyncMock(return_value=FakeResponse())):
            resp = self.client.get(
                f"/api/weather/center/{self.center_id}",
                params={"next_24h": "true"},
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["available"])
        self.assertEqual(len(data["hours"]), 25)
        self.assertEqual(data["hours"][0]["time_iso"], start_utc.strftime("%Y-%m-%dT%H:00"))
        self.assertEqual(
            data["hours"][-1]["time_iso"],
            (start_utc + timedelta(hours=24)).strftime("%Y-%m-%dT%H:00"),
        )

        # Verifica fallback automatico su MET Norway se Open-Meteo risponde 429 (es. IP cloud condivisi)
        weather_service._weather_cache.clear()

        class RateLimitedResponse:
            status_code = 429

        class MetNoResponse:
            status_code = 200

            def json(self):
                return {
                    "properties": {
                        "timeseries": [
                            {
                                "time": (start_utc + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00:00Z"),
                                "data": {
                                    "instant": {"details": {"air_temperature": 5.5 + (h % 4)}},
                                    "next_1_hours": {
                                        "summary": {"symbol_code": "rain" if h == 2 else "fair_day"},
                                        "details": {"precipitation_amount": 1.2 if h == 2 else 0.0},
                                    },
                                },
                            }
                            for h in range(6)
                        ]
                    }
                }

        async def mock_get(_self, url, **_kwargs):
            if "open-meteo" in url:
                return RateLimitedResponse()
            return MetNoResponse()

        with patch("app.services.weather_service.httpx.AsyncClient.get", new=mock_get):
            fb_resp = self.client.get(
                f"/api/weather/center/{self.center_id}",
                params={"next_24h": "true"},
            )

        self.assertEqual(fb_resp.status_code, 200)
        fb_data = fb_resp.json()
        self.assertTrue(fb_data["available"])
        self.assertEqual(len(fb_data["hours"]), 6)
        self.assertTrue(fb_data["has_rain_risk"])

    def test_neon_database_url_normalization_and_spa_routing(self) -> None:
        from app.config import Settings
        from app.main import FRONTEND_DIST_DIR

        self.assertEqual(
            Settings.normalize_database_url("postgres://u:p@ep-test.neon.tech/db?sslmode=require"),
            "postgresql+psycopg://u:p@ep-test.neon.tech/db?sslmode=require",
        )
        self.assertEqual(
            Settings.normalize_database_url("postgresql://u:p@ep-test.neon.tech/db"),
            "postgresql+psycopg://u:p@ep-test.neon.tech/db",
        )
        self.assertEqual(
            Settings.normalize_database_url("sqlite:///:memory:"),
            "sqlite:///:memory:",
        )

        # Le rotte API inesistenti devono sempre restituire 404 JSON, mai index.html
        missing_api = self.client.get("/api/non-existent-route")
        self.assertEqual(missing_api.status_code, 404)
        self.assertEqual(missing_api.json().get("detail"), "Not Found")

        # Se frontend/dist/index.html è presente, anche le route SPA rispondono 200 HTML
        if (FRONTEND_DIST_DIR / "index.html").is_file():
            spa_resp = self.client.get("/centers/1")
            self.assertEqual(spa_resp.status_code, 200)
            self.assertIn("text/html", spa_resp.headers.get("content-type", ""))

        # Verifica idempotenza e creazione automatica dati demo futuri (seed.py)
        from app.models.booking import Booking
        from app.models.enums import BookingStatus
        from app.seed import ensure_fresh_demo_bookings

        db = self.SessionTesting()
        try:
            u1 = User(
                email="luca@studenti.unimore.it",
                password_hash=hash_password("pitchpulse123"),
                full_name="Luca Demo",
                role=UserRole.PLAYER,
            )
            u2 = User(
                email="matteo@studenti.unimore.it",
                password_hash=hash_password("pitchpulse123"),
                full_name="Matteo Demo",
                role=UserRole.PLAYER,
            )
            cfg_5 = PitchConfig(
                physical_pitch_id=self.pitch_id,
                label="Campo Calcetto B (Calcio a 5)",
                format=5,
                split_group=SplitGroup.SINGLE_5,
                zone_start=0,
                zone_end=100,
                requires_approval=False,
                price_per_hour=50.0,
                is_active=True,
            )
            cfg_7n = PitchConfig(
                physical_pitch_id=self.pitch_id,
                label="Campo Centrale A — Metà Nord (Calcio a 7)",
                format=7,
                split_group=SplitGroup.SPLIT_2X7,
                zone_start=0,
                zone_end=50,
                requires_approval=True,
                price_per_hour=75.0,
                is_active=True,
            )
            db.add_all([u1, u2, cfg_5, cfg_7n])
            db.flush()

            past_start = datetime.now(timezone.utc) - timedelta(days=2)
            db.add(
                Booking(
                    pitch_config_id=cfg_5.id,
                    organizer_id=u1.id,
                    start_time=past_start,
                    end_time=past_start + timedelta(hours=1),
                    status=BookingStatus.CONFIRMED,
                    open_lobby=True,
                    missing_players=2,
                )
            )
            db.commit()

            self.assertTrue(ensure_fresh_demo_bookings(db))
            db.commit()

            now_utc = datetime.now(timezone.utc)
            future_lobbies = (
                db.query(Booking)
                .filter(
                    Booking.status == BookingStatus.CONFIRMED,
                    Booking.open_lobby.is_(True),
                    Booking.missing_players > 0,
                    Booking.end_time >= now_utc,
                )
                .count()
            )
            future_pending = (
                db.query(Booking)
                .filter(
                    Booking.status == BookingStatus.PENDING_APPROVAL,
                    Booking.end_time >= now_utc,
                )
                .count()
            )
            self.assertEqual(future_lobbies, 1)
            self.assertEqual(future_pending, 1)
            self.assertFalse(ensure_fresh_demo_bookings(db))
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
