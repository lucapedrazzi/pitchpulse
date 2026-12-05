# PitchPulse — Linee guida di progetto per l'Agente

Questo file definisce le convenzioni e i vincoli del progetto **PitchPulse** (tesina individuale per l'esame di **Tecnologie Web — AA 2026-2027**).

## 1. Principi di sviluppo (Vincoli d'Esame)
- **Codice chiaro e difendibile all'orale**: scrivere codice Python e React lineare, modulare, leggibile e ben strutturato. Evitare astrazioni superflue o "magie" difficili da spiegare durante la discussione di 10 minuti.
- **Documentazione in italiano**: docstring brevi sulle funzioni/classi principali e commenti mirati sul *perché* delle scelte architetturali (trade-off, lock SQL, async).
- **Trasparenza AI**: mantenere aggiornata la sezione *Dichiarazione uso di AI* in `README.md` come richiesto dal bando.
- **Presentazione finale**: la presentazione (max 10 minuti, PDF/PPT) andrà salvata in `slides/`.

## 2. Regole di Dominio Applicativo & Invarianti
- **Città di riferimento**: **Modena** (dati dimostrativi realistici centrati su CUS Modena e polisportive cittadine).
- **Nessun arbitro in piattaforma**: la gestione arbitrale resta completamente esterna all'app.
- **Affiliazione centri & RBAC**: più centri sportivi sulla mappa cittadina; visibili pubblicamente (inclusi `GET /api/centers/{id}` e `GET /api/tickets`) solo se `partnership_status == APPROVED`, salvo accesso autenticato di `CENTER_MANAGER` proprietario o `PLATFORM_ADMIN`.
- **Campi modulari (`5`, `7`, `9`, `11`)**: un `PhysicalPitch` a 11 può esporre più `PitchConfig` con intervalli spaziali `[zone_start, zone_end]` in `0..100`. Le configurazioni divise hanno `requires_approval = True` e richiedono conferma del `CENTER_MANAGER`.
- **Concorrenza**: le prenotazioni e le approvazioni devono controllare conflitti sugli intervalli sovrapposti usando transazioni SQL (`SELECT ... FOR UPDATE`).
- **Bacheca *"Manca il Decimo"* & Profilo Giocatore**: gli utenti hanno `preferred_position` (`PORTIERE`, `DIFENSORE`, `CENTROCAMPISTA`, `ATTACCANTE`, `JOLLY`), `city`, `notify_open_matches`, `telegram_chat_id` e campi profilo opzionali `age` (`10..100`), `preferred_play_time`, `preferred_play_days` e `skill_level` (`PRINCIPIANTE`, `INTERMEDIO`, `COMPETITIVO`) gestibili in `/profile` (`ProfilePage.jsx` via `PATCH /api/auth/me/preferences` + statistiche `GET /api/auth/me/stats`); le prenotazioni aperte specificano `needed_position` e `skill_level`, supportano durate flessibili (`1h`, `1h30`, `2h`) e condivisione rapida / WhatsApp (`MatchShareActions.jsx`, `frontend/src/utils/share.js`).
- **Autenticazione Google & Calendario**: supporto Google Sign-In tramite `GOOGLE_CLIENT_ID` (`GET /api/auth/google/config` e `POST /api/auth/google` con login/auto-registrazione in un clic al primo accesso, blocco `PLATFORM_ADMIN` -> `403`) e componente `GoogleAuthButton.jsx`; esportazione slot/prenotazioni su Google Calendar tramite `frontend/src/utils/calendar.js` e `GoogleCalendarButton.jsx`.
- **Manutenzione**: ticket guasti con coordinate `(coord_x, coord_y)` su mappa `<svg>` del campo e propagazione dell'inagibilità (`LOW`, `NIGHT_BLOCK`, `SECTOR_BLOCK`, `TOTAL_BLOCK`).
- **Date UTC & Fuso Italiano**: tutte le date in risposta backend (`BookingOut`, `TicketOut`, `SlotAvailabilityOut`, `LobbyParticipantOut`, `UserOut`, `CenterOut`, `NotificationOut`, `SlotAlertOut`) devono essere serializzate in UTC esplicito tramite `ensure_utc(...).isoformat()`; il frontend converte centralmente gli orari visibili all'utente nel fuso italiano (`Europe/Rome`) tramite `frontend/src/utils/datetime.js`. Gli schemi di input usano `ConfigDict(str_strip_whitespace=True)` per rifiutare stringhe di soli spazi e rifiutano `null` esplicito sui campi non annullabili negli aggiornamenti `PUT`.

## 3. Design Pattern da Rispettare nelle Modifiche Future
- **Observer** (`backend/app/services/match_observer.py`): usare `match_event_publisher.notify(LobbyOpenedEvent(...), db)` per la bacheca (`RoleMatchNotificationObserver`, `LobbyBroadcastObserver`) e `slot_event_publisher.notify(SlotFreedEvent(...), db)` (`SlotFreedNotificationObserver`) per gli avvisi *"Avvisami se si libera"* (`SlotAlert` / `/api/bookings/alerts`, `NotificationType.SLOT_FREED`).
- **Strategy** (`backend/app/services/ticket_strategies.py`): valutare la gravità dei guasti tramite `get_ticket_impact_strategy(severity).affects_slot(...)` senza duplicare blocchi `if/elif` tra `conflict_engine.py` e `tickets.py`.
- **Factory** (`backend/app/services/pitch_factory.py`): generare preset modulari (`FULL_11`, `SPLIT_2X7`, `SPLIT_2X9`, `SPLIT_3X5`) tramite `PitchLayoutFactory.build_configs(...)`.
- **Channel Strategy** (`backend/app/services/notifier.py`): inviare notifiche tramite `NotificationDispatcher` e implementazioni di `NotificationChannel` (`WebSocketChannel`, `TelegramChannel`).

- **Service Layer & Thin Routers**: la logica applicativa di centri e prenotazioni risiede in `backend/app/services/center_service.py` (`CenterService`) e `backend/app/services/booking_service.py` (`BookingService`), che sollevano eccezioni di dominio (`DomainError`, `SlotConflictError`, `NotFoundError`, `ForbiddenError`, `ConflictError`, `BusinessRuleError` in `backend/app/services/exceptions.py`) tradotte globalmente in `main.py`.
- **Sicurezza, Cookie HttpOnly & Upload**: autenticazione via cookie `HttpOnly` + `SameSite=Lax` (`pp_access_token` a breve durata + `pp_refresh_token` su `/api/auth`, con `/api/auth/session`, `/api/auth/refresh`, `/api/auth/logout` e supporto Bearer per Swagger/test), rate limiting in-memory (`rate_limiter.py`) sugli endpoint `/api/auth/*`, e verifica dei magic bytes reali (`detect_image_format` in `tickets.py`) sugli upload immagini.
- **Migrazioni & Resilienza Frontend**: schema versionato in `backend/alembic/` (`alembic upgrade head`, revisione iniziale `0001_initial_schema`) mantenendo `create_all` + `ALTER TABLE` idempotenti al boot locale; frontend protetto da `ErrorBoundary.jsx` attorno ad `<App />`.

## 4. Stack & Ambiente Locale (Windows)
- **Backend**: `backend/` — Python 3.12+, FastAPI (ASGI), SQLAlchemy 2.0, Alembic, Pydantic v2, `bcrypt`, `pyjwt`, `httpx`, `pytest` (`backend/tests/`).
- **Frontend**: `frontend/` — React 18 + Vite (porta `5173`), Leaflet, Lucide Icons, CSS Custom Design System bianco/azzurro elettrico (`src/index.css`), 10 pagine dedicate (`ExplorePage`, `MapPage`, `CenterBookingPage`, `MyBookingsPage`, `ProfilePage`, `LobbyPage`, `MaintenancePage`, `ManagerDashboard`, `AdminPage`, `AuthPage`), componenti Google OAuth/Calendar (`GoogleAuthButton.jsx`, `GoogleCalendarButton.jsx`, `src/utils/calendar.js`) e widget meteo stile iOS/Android (`src/components/WeatherWidget.jsx`).
- **Database, Deploy & CI**: in locale PostgreSQL 16 + Adminer via `docker-compose.yml` (`localhost:5432` e `http://localhost:8080`); in produzione PostgreSQL serverless su **Neon** (`neon.ts`) e deploy single-origin **Render** (`Dockerfile`, `.dockerignore`, `render.yaml`); workflow CI in `.github/workflows/ci.yml`.
- **Shell**: su Windows PowerShell 5.1 usare `;` invece di `&&` per concatenare comandi.
