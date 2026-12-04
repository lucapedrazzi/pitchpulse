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
- **Bacheca *"Manca il Decimo"* & Profilo Giocatore**: gli utenti hanno `preferred_position` (`PORTIERE`, `DIFENSORE`, `CENTROCAMPISTA`, `ATTACCANTE`, `JOLLY`), `city` e `notify_open_matches`; le prenotazioni aperte specificano `needed_position`.
- **Manutenzione**: ticket guasti con coordinate `(coord_x, coord_y)` su mappa `<svg>` del campo e propagazione dell'inagibilità (`LOW`, `NIGHT_BLOCK`, `SECTOR_BLOCK`, `TOTAL_BLOCK`).
- **Date UTC & Fuso Italiano**: tutte le date in risposta backend (`BookingOut`, `TicketOut`, `SlotAvailabilityOut`, `LobbyParticipantOut`) devono essere serializzate in UTC esplicito tramite `ensure_utc(...).isoformat()`; il frontend converte centralmente gli orari visibili all'utente nel fuso italiano (`Europe/Rome`) tramite `frontend/src/utils/datetime.js`. Gli schemi di input usano `ConfigDict(str_strip_whitespace=True)` per rifiutare stringhe di soli spazi.

## 3. Design Pattern da Rispettare nelle Modifiche Future
- **Observer** (`backend/app/services/match_observer.py`): usare `match_event_publisher.notify(LobbyOpenedEvent(...), db)` invece di interrogare manualmente gli utenti nei router (`RoleMatchNotificationObserver`, `LobbyBroadcastObserver`).
- **Strategy** (`backend/app/services/ticket_strategies.py`): valutare la gravità dei guasti tramite `get_ticket_impact_strategy(severity).affects_slot(...)` senza duplicare blocchi `if/elif` tra `conflict_engine.py` e `tickets.py`.
- **Factory** (`backend/app/services/pitch_factory.py`): generare preset modulari (`FULL_11`, `SPLIT_2X7`, `SPLIT_2X9`, `SPLIT_3X5`) tramite `PitchLayoutFactory.build_configs(...)`.
- **Channel Strategy** (`backend/app/services/notifier.py`): inviare notifiche tramite `NotificationDispatcher` e implementazioni di `NotificationChannel` (`WebSocketChannel`, `TelegramChannel`).

## 4. Stack & Ambiente Locale (Windows)
- **Backend**: `backend/` — Python 3.12+, FastAPI (ASGI), SQLAlchemy 2.0, Pydantic v2, `bcrypt`, `pyjwt`, `httpx`, `pytest` (`backend/tests/`).
- **Frontend**: `frontend/` — React 18 + Vite (porta `5173`), Leaflet, Lucide Icons, CSS Custom Design System bianco/azzurro elettrico (`src/index.css`), pagine dedicate (`ExplorePage`, `MapPage`, `CenterBookingPage`, `MyBookingsPage`, `LobbyPage`, `MaintenancePage`, `ManagerDashboard`, `AdminPage`, `AuthPage`) e widget meteo stile iOS/Android (`src/components/WeatherWidget.jsx`).
- **Database & CI**: PostgreSQL 16 + Adminer gestiti via `docker-compose.yml` (`localhost:5432` e `http://localhost:8080`); workflow CI in `.github/workflows/ci.yml`.
- **Shell**: su Windows PowerShell 5.1 usare `;` invece di `&&` per concatenare comandi.
