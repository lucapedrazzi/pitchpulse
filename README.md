# PitchPulse

![CI](https://github.com/lucapedrazzi/pitchpulse/actions/workflows/ci.yml/badge.svg)

> Piattaforma web real-time per la prenotazione di campi da calcio modulari (`5`, `7`, `9`, `11`), bacheca *"Manca il Decimo"* con notifiche per ruolo (Pattern Observer) e gestione della manutenzione impianti su Modena.  
> *Progetto individuale per il modulo di **Tecnologie Web** (AA 2026–2027).*

---

## a) Obiettivo e problema risolto

**PitchPulse** è una piattaforma web real-time per la prenotazione e la gestione integrata di campi da calcio modulari (`5`, `7`, `9`, `11`) nell'area di **Modena**, pensata per giocatori, gestori di centri sportivi e amministratori della rete.

L'applicazione affronta due criticità ricorrenti nei centri sportivi cittadini: le sovrapposizioni (*overbooking*) dovute alla suddivisione manuale di un campo a 11 in sottocampi più piccoli, e la gestione informale dei guasti che resta scollegata dal calendario degli orari prenotabili.

Con PitchPulse gli utenti possono:
* **Cercare e prenotare campi**: esplorare i centri approvati sulla mappa di Modena, filtrare per formato e copertura, consultare il meteo orario con suggerimento automatico di campi coperti in caso di pioggia, scegliere durate flessibili (`1h`, `1h30`, `2h`), attivare avvisi *"Avvisami se si libera"*, condividere l'invito su WhatsApp ed esportare la partita su Google Calendar.
* **Gestire campi modulari senza overbooking**: prenotare un campo a 11 intero oppure richiedere una configurazione divisa (`2×7`, `2×9`, `3×5`) modellata su intervalli spaziali `[0..100]`, con approvazione del gestore e controlli transazionali anti-conflitto.
* **Completare le squadre (*"Manca il Decimo"*)**: pubblicare o cercare partite aperte filtrabili per formato, centro, ruolo e livello di gioco, notificando in tempo reale i giocatori compatibili in città.
* **Segnalare e gestire i guasti**: posizionare un pin geolocalizzato sulla mappa `<svg>` del campo allegando una foto e propagando automaticamente eventuali blocchi sugli slot interessati (serali, di settore o totali).

---

## Anteprima Interfaccia

| Home & Centri Sportivi (Modena) | Prenotazione Campo & Meteo Orario |
| :---: | :---: |
| ![Home PitchPulse](docs/screenshots/home.png) | ![Prenotazione Centro e Meteo](docs/screenshots/center-booking.png) |

| Gestione "Le mie prenotazioni" | Profilo Giocatore & Preferenze |
| :---: | :---: |
| ![Le mie prenotazioni](docs/screenshots/my-bookings.png) | ![Profilo PitchPulse](docs/screenshots/profile.png) |

---

## b) Architettura, Design Pattern e Stack Tecnologico

```mermaid
flowchart TB
    subgraph Client["Frontend Browser (SPA)"]
        UI["React 18 + Vite + CSS Design System"]
        Map["Leaflet + OpenStreetMap (Modena)"]
        SVG["Mappa Campo SVG Interattiva"]
    end

    subgraph Backend["Backend Python (FastAPI ASGI)"]
        API["REST API + JWT RBAC (3 Ruoli)"]
        WS["WebSocket Hub"]
        Engine["Motore Conflitti [0..100] & Guasti"]
        Obs["MatchEventPublisher (Observer Pattern)"]
    end

    subgraph Storage["Persistenza Dati (Docker / Neon)"]
        DB[("PostgreSQL 16 (Docker / Neon Serverless)")]
        Media["Upload Foto Guasti (/uploads)"]
    end

    subgraph External["API Esterne"]
        Meteo["Open-Meteo + Fallback MET Norway (Cache TTL 30m)"]
        TG["Telegram Bot API"]
        Google["Google Identity Services (OAuth 2.0) & Calendar"]
    end

    UI <-->|"Fetch JSON / Multipart"| API
    UI <-->|"Eventi Live & Notifiche"| WS
    UI -->|"Mappa Centri"| Map
    UI -->|"Pin Guasti"| SVG
    UI <-->|"Google Sign-In / Export Evento"| Google
    API --> Engine
    API --> Obs
    API -->|"Verifica Token OAuth"| Google
    Engine <-->|"Transazioni ACID + FOR UPDATE"| DB
    Obs -->|"RoleMatchNotificationObserver"| WS
    Obs -->|"Alert Push"| TG
    API -->|"Media"| Media
    Engine -->|"Async httpx"| Meteo
```

### Stack Tecnologico e Scelte Architetturali

* **Frontend (SPA)**: **React 18 + Vite + CSS Custom Design System (`index.css`) + Leaflet + Lucide Icons** — Single Page Application organizzata su **10 viste principali** (`Home`, `Mappa`, `Prenotazione Centro`, `Le mie prenotazioni`, `Profilo`, `Manca il Decimo`, `Guasti`, `Gestore`, `Admin`, `Login/Registrazione`) protetta da `ErrorBoundary.jsx`, con layout responsive bianco/azzurro elettrico e conversione centralizzata UTC → `Europe/Rome` (`src/utils/datetime.js`).
* **Backend (ASGI)**: **Python 3.12+ + FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2**  
  * *Trade-off vs Flask (WSGI)*: scelto **FastAPI** su standard asincrono ASGI per supportare nativamente **WebSocket** persistenti, chiamate HTTP non bloccanti (`httpx`) verso API esterne e validazione automatica dei payload con Pydantic v2 (stripping degli spazi e serializzazione UTC esplicita) e documentazione **OpenAPI** integrata.
  * *Service Layer*: logica applicativa incapsulata in `BookingService` e `CenterService` con eccezioni di dominio (`DomainError` tradotte globalmente in `main.py`) per mantenere router sottili e testabili. Schema DB versionato con **Alembic** (`0001_initial_schema`, `0002_skill_level_and_slot_alerts`).
* **Database (RDBMS)**: **PostgreSQL 16** (Docker Compose in locale, **Neon Serverless** in produzione)  
  * *Trade-off vs NoSQL / SQLite*: scelto un RDBMS per garantire integrità referenziale tra centri, terreni fisici, configurazioni divisibili e prenotazioni, e per prevenire *race condition* e *phantom read* tramite **transazioni ACID** e lock pessimistici (`SELECT ... FOR UPDATE`).
* **Deploy & CI/CD**: `Dockerfile` multi-stage che serve frontend e backend sullo stesso origin HTTPS su **Render** (ideale per cookie `HttpOnly` e WebSocket senza problemi cross-origin) e pipeline **GitHub Actions** (`.github/workflows/ci.yml`).

### Funzionalità e Integrazioni di Sistema

* **Motore Anti-Conflitto `[0..100]` e Waitlist**: controllo congiunto di sovrapposizioni temporali e spaziali sullo stesso `PhysicalPitch`, supporto alle durate flessibili (`1h`, `1h30`, `2h`), coda di approvazione divisioni per il gestore e lista d'attesa *"Avvisami se si libera"* (`POST /api/bookings/alerts`).
* **Real-Time & Notifiche**: hub **WebSocket** (`/ws`) per aggiornamenti live di calendario, bacheca e campanella notifiche in-app, affiancato dal recapito asincrono opzionale tramite **Telegram Bot API**.
* **Mappa Cittadina e Meteo Resiliente**: mappa interattiva **Leaflet + OpenStreetMap** su Modena e widget previsioni orarie (`WeatherWidget.jsx`) alimentato da **Open-Meteo API** con fallback automatico su **MET Norway** (`api.met.no`, cache TTL 30 minuti) e suggerimento di campi coperti in caso di rischio pioggia.
* **Manutenzione Geolocalizzata**: segnalazione guasti su mappa `<svg>` interattiva (`(coord_x, coord_y)`) con allegato fotografico (`/uploads`) e ricalcolo automatico dell'agibilità degli slot (`LOW`, `NIGHT_BLOCK`, `SECTOR_BLOCK`, `TOTAL_BLOCK`).
* **Account, Profilo & Condivisione**: **Google Sign-In** (OAuth 2.0 / GIS via `GET /api/auth/google/config` e `POST /api/auth/google`), esportazione partite su **Google Calendar** (`GoogleCalendarButton.jsx`), invito rapido / WhatsApp (`MatchShareActions.jsx`) e pagina `/profile` con ruolo preferito, livello di gioco (`Principiante` / `Intermedio` / `Competitivo`) e statistiche (`GET /api/auth/me/stats`).

### Design Pattern Applicati

1. **Observer** (`backend/app/services/match_observer.py`): `MatchEventPublisher` (*Subject*) emette `LobbyOpenedEvent` verso `RoleMatchNotificationObserver` e `LobbyBroadcastObserver`; `SlotEventPublisher` emette `SlotFreedEvent` verso `SlotFreedNotificationObserver` per notificare gli utenti in lista d'attesa quando uno slot torna libero.
2. **Strategy** (`backend/app/services/ticket_strategies.py`): `TicketImpactStrategy` incapsula la valutazione dei guasti (`LowImpactStrategy`, `NightBlockStrategy`, `SectorBlockStrategy`, `TotalBlockStrategy`) evitando duplicazioni tra motore di disponibilità e propagazione ticket.
3. **Factory** (`backend/app/services/pitch_factory.py`): `PitchLayoutFactory` genera automaticamente configurazioni modulari coerenti sui sotto-intervalli `[0..100]` (`FULL_11`, `SPLIT_2X7`, `SPLIT_2X9`, `SPLIT_3X5`) tramite `POST /api/centers/pitches/{id}/apply-preset`.
4. **Channel Strategy** (`backend/app/services/notifier.py`): `NotificationDispatcher` orchestra l'invio disaccoppiato attraverso implementazioni di `NotificationChannel` (`WebSocketChannel` e `TelegramChannel`).

### Sicurezza e Controllo Accessi (RBAC)

* **RBAC a 3 ruoli**: `PLAYER`, `CENTER_MANAGER` e `PLATFORM_ADMIN`, con isolamento dei centri `PENDING`/`SUSPENDED` sulle rotte pubbliche e blocco `403` sull'auto-registrazione come `PLATFORM_ADMIN`.
* **Autenticazione e Sessioni**: hashing password con `bcrypt`, doppio **JWT HS256** (`Access` breve + `Refresh`) salvati in **cookie `HttpOnly`** con `SameSite=Lax` (`Secure` su HTTPS, endpoint `/api/auth/session`, `/api/auth/refresh`, `/api/auth/logout`, zero token in `localStorage`) e verifica server-side dei token Google ID.
* **Hardening API e Upload**: *rate limiting* sliding-window (`429 Too Many Requests`) sugli endpoint `/api/auth/*`, HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), validazione dei **magic bytes reali** (JPEG/PNG/WEBP, max 5 MB) sugli upload e protezione da *path traversal*.

### Schema Relazionale (ER)

```mermaid
erDiagram
    USERS ||--o{ CENTERS : "gestisce"
    CENTERS ||--o{ PHYSICAL_PITCHES : "ospita"
    PHYSICAL_PITCHES ||--|{ PITCH_CONFIGS : "espone"
    USERS ||--o{ BOOKINGS : "prenota"
    PITCH_CONFIGS ||--o{ BOOKINGS : "riguarda"
    BOOKINGS ||--o{ LOBBY_PARTICIPANTS : "raccoglie"
    USERS ||--o{ LOBBY_PARTICIPANTS : "aderisce"
    PHYSICAL_PITCHES ||--o{ MAINTENANCE_TICKETS : "riceve"
    USERS ||--o{ MAINTENANCE_TICKETS : "segnala"
    USERS ||--o{ NOTIFICATIONS : "riceve"
    USERS ||--o{ SLOT_ALERTS : "attiva avviso"
    PITCH_CONFIGS ||--o{ SLOT_ALERTS : "monitorato da"
```

---

## c) Istruzioni di installazione, avvio e test

> **Versione online già attiva (senza installazione):**  
> Se vuoi provare subito **PitchPulse** senza installare nulla in locale, puoi accedere direttamente all'istanza pubblicata su **Render + Neon**:  
> 👉 **[https://pitchpulse-20jy.onrender.com](https://pitchpulse-20jy.onrender.com)**  
> *(Nota: sul piano gratuito di Render il servizio va in stand-by dopo alcuni minuti di inattività, quindi il primo caricamento può richiedere ~30–50 secondi. Sul sito online sono già disponibili i dati demo su Modena, l'accesso con Google in un clic e gli account rapidi della sezione 4).*

In alternativa, se vuoi installare ed eseguire l'applicazione **in locale** (o replicarla su una tua istanza), segui i passaggi seguenti.

### Prerequisiti (per esecuzione in locale)
* **Docker Desktop** (per PostgreSQL e Adminer)
* **Python 3.12+**
* **Node.js 20+**

### 1. Avviare PostgreSQL e Adminer con Docker
Dalla radice del repository:
```bash
docker compose up -d
```
*(In caso di reset completo dello schema demo: `docker compose down -v; docker compose up -d`).*
* PostgreSQL attivo su `localhost:5432` (`db: pitchpulse`, `user: pitchpulse_user`).
* **Adminer** (UI web per ispezionare il DB) disponibile su `http://localhost:8080`.

### 2. Configurare l'ambiente (`.env`), popolare i dati demo su Modena e avviare il Backend (FastAPI)
Dalla radice del repository, copia il template `.env.example` in `backend/.env` (opzionale per l'uso base, necessario per abilitare **Google Sign-In** o **Telegram Bot**):
```powershell
Copy-Item .env.example backend\.env
```
* **`GOOGLE_CLIENT_ID`** (opzionale, in `backend/.env`): abilita il pulsante reale Google Sign-In su `/auth` (assicurati di inserire `http://localhost:5173` e `http://localhost` tra le *Origini JavaScript autorizzate* in Google Cloud Console; in alternativa è supportato anche `VITE_GOOGLE_CLIENT_ID` in `frontend/.env`).
* **`TELEGRAM_BOT_TOKEN`** (opzionale, in `backend/.env`): abilita l'invio di notifiche reali tramite Telegram Bot API.

Poi avvia il backend:
```bash
cd backend
python -m venv .venv
# Su Windows PowerShell:
.venv\Scripts\Activate.ps1
# Su Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
# Opzionale per migrazioni versionate Alembic (0001_initial_schema, 0002_skill_level_and_slot_alerts):
# alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```
* Documentazione interattiva API (Swagger): `http://localhost:8000/docs`

### 3. Avviare il Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
* Applicazione web disponibile su `http://localhost:5173`.

### 4. Account Demo Precaricati (password: `pitchpulse123`)

| Ruolo | Email | Note Demo |
| :--- | :--- | :--- |
| **Giocatore 1** | `luca@studenti.unimore.it` | Ruolo `CENTROCAMPISTA`, città `Modena` |
| **Giocatore 2** | `matteo@studenti.unimore.it` | Ruolo `PORTIERE`, riceve alert Observer per partite a Modena |
| **Gestore Centro** | `gestore.cus@pitchpulse.it` | Gestisce **CUS Modena (Demo)** (richieste divisione & guasti) |
| **Admin Rete** | `admin@pitchpulse.it` | Approva/sospende centri (es. **Polisportiva Sacca** in `PENDING`) |

### 5. Eseguire i Test Automatici Backend (`pytest`)
La suite backend comprende **28 test automatici** (`12` test unitari di dominio in `tests/test_domain_logic.py` + `16` test di integrazione HTTP in `tests/test_api_integration.py`, eseguiti anche in CI da `.github/workflows/ci.yml`):
```bash
cd backend
pytest
```

### 6. Replicare il deploy online gratuito (Render + Neon)
Oltre all'esecuzione in locale e all'istanza già online su `https://pitchpulse-20jy.onrender.com`, PitchPulse include un `Dockerfile` multi-stage (Frontend React + Backend FastAPI sullo **stesso dominio HTTPS**, ideale per WebSocket e cookie `HttpOnly`) e un Blueprint `render.yaml` per pubblicarne una copia personale:

1. **Database PostgreSQL su Neon (`neon.tech`)**: crea un progetto gratuito (es. regione `aws-eu-central-1` / Frankfurt) e copia la connection string PostgreSQL del ramo `production`.
2. **Hosting su Render (`render.com`)**: crea un **Web Service** collegando questo repository GitHub con **Language: `Docker`** (`Dockerfile Path: ./Dockerfile`), oppure usa **New + → Blueprint** (`render.yaml`).
3. **Variabili d'ambiente su Render**:
   * `DATABASE_URL`: incolla la stringa copiata da Neon (`postgres://` o `postgresql://` vengono normalizzati automaticamente in `postgresql+psycopg://`).
   * `FRONTEND_ORIGIN`: URL pubblico assegnato da Render (es. `https://pitchpulse-20jy.onrender.com`, senza `/` finale).
   * `GOOGLE_CLIENT_ID` *(opzionale)*: il tuo Client ID Google, aggiungendo l'URL `https://<tuo-servizio>.onrender.com` tra le *Origini JavaScript autorizzate* nella Google Cloud Console.
   * `COOKIE_SECURE=true` e `AUTO_SEED_DEMO=true` (al primo avvio crea automaticamente le tabelle e popola centri e account demo su Neon se il DB è vuoto).

---

## d) Dichiarazione uso di AI

Si dichiara che per la realizzazione del presente progetto software ci si è avvalsi dell'ausilio dei seguenti strumenti di Intelligenza Artificiale Generativa:

* **Antigravity (Google DeepMind)**: utilizzato come supporto per brainstorming architetturale, analisi dei trade-off tecnologici, generazione dello scheletro iniziale del progetto e supporto allo sviluppo, al testing e alla documentazione.

L'architettura del software, la logica di business (modellazione dei campi modulari a intervalli `[0..100]`, flusso di approvazione divisioni, integrazione tra manutenzione e disponibilità slot, applicazione del Design Pattern Observer per gli annunci per ruolo) e le scelte progettuali rimangono frutto dell'elaborazione dell'autore. L'autore dichiara di aver effettuato personalmente la verifica funzionale e di sicurezza del codice presentato, assumendosi la piena e personale responsabilità del progetto.
