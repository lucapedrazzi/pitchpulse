# PitchPulse

![CI](https://github.com/lucapedrazzi/pitchpulse/actions/workflows/ci.yml/badge.svg)

> Piattaforma web real-time per la prenotazione di campi da calcio modulari (`5`, `7`, `9`, `11`), bacheca *"Manca il Decimo"* con notifiche per ruolo (Pattern Observer) e gestione della manutenzione impianti su Modena.  
> *Progetto individuale per il modulo di **Tecnologie Web** (AA 2026–2027).*

---

## a) Obiettivo e problema risolto

Nei centri sportivi cittadini convivono due criticità gestionali spesso scollegate:

1. **Prenotazioni di campi modulari su richiesta**: un campo regolamentare a 11 può essere fisicamente diviso in più configurazioni (es. `2 campi a 7`, `2 campi a 9`, `3 campi a 5`), ma solo previa verifica di disponibilità dell'impianto (porte mobili, reti divisorie, personale). La gestione manuale genera sovrapposizioni (*overbooking*) e rende difficile trovare gli ultimi giocatori mancanti (soprattutto ruoli chiave come il portiere).
2. **Manutenzione disaccoppiata dal calendario**: i guasti (torri faro fulminate, danni al sintetico, reti rotte) vengono segnalati informalmente senza impatto automatico sugli slot prenotabili.

**PitchPulse** mette in rete i centri sportivi convenzionati di **Modena** su una mappa cittadina, gestisce le richieste di divisione campo tramite un modello a intervalli spaziali `[0..100]`, integra una bacheca *"Manca il Decimo"* guidata dal **Design Pattern Observer** e collega i ticket di guasto (con pin su mappa `<svg>` e foto) all'agibilità effettiva degli slot.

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

### Scelte Ingegneristiche & Trade-off

* **Frontend**: **React 18 + Vite + CSS Custom Design System (`index.css`) + Leaflet + Lucide Icons** — SPA reattiva su **10 viste principali** (Home con hero panoramica, Mappa Modena, Prenotazione Centro, Le mie prenotazioni, Profilo (`/profile`, con pulsante rosso `Esci` in fondo), Manca il Decimo, Guasti, Gestore, Admin, Login/Registrazione) protetta da `ErrorBoundary.jsx`, con navbar compatta (campanella notifiche e solo nome giocatore in alto a destra sulla stessa riga del brand, separati su mobile/tablet dai link delle pagine con una linea sottile), tema chiaro bianco/azzurro elettrico, widget meteo orario giorno/notte (`WeatherWidget.jsx`), autenticazione Google (`GoogleAuthButton.jsx`), esportazione eventi su Google Calendar (`GoogleCalendarButton.jsx` + `src/utils/calendar.js`) e conversione centralizzata degli orari in fuso italiano `Europe/Rome` (`src/utils/datetime.js`) sopra API UTC.
* **Backend**: **Python + FastAPI (ASGI) + SQLAlchemy 2.0 + Alembic + Pydantic v2**  
  * *Trade-off vs Flask (WSGI)*: scelto **FastAPI** su standard asincrono ASGI per supportare nativamente **WebSocket** persistenti, chiamate HTTP non bloccanti (`httpx`) verso Open-Meteo / MET Norway e Telegram, e validazione automatica dei payload (incluso stripping degli spazi e serializzazione UTC). Architettura a **Service Layer** (`BookingService`, `CenterService` + `DomainError` handler globale) per mantenere router sottili e testabili.
  * **Sicurezza**: sessioni con **cookie `HttpOnly` (`SameSite=Lax`)** a doppio token (`Access` breve + `Refresh` con endpoint `/api/auth/session`, `/api/auth/refresh`, `/api/auth/logout`, zero token in `localStorage`), **rate limiting** sugli endpoint `/api/auth/*` (`429 Too Many Requests`), blocco auto-registrazione `PLATFORM_ADMIN`, **HTTP security headers** (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) e verifica dei **magic bytes reali** (JPEG/PNG/WEBP) sugli upload foto guasti.
* **Database**: **PostgreSQL 16** (Docker in locale, **Neon Serverless** in produzione)  
  * *Trade-off vs NoSQL / SQLite*: scelto un RDBMS per garantire integrità referenziale tra centri, terreni fisici, configurazioni divisibili e prenotazioni, e per prevenire *race condition* e *phantom read* tramite **transazioni ACID** e lock a livello di riga (`SELECT ... FOR UPDATE`).
* **Design Pattern Applicati (Architettura Pulita & Estendibile)**:
  1. **Observer** (`backend/app/services/match_observer.py`): `MatchEventPublisher` (*Subject*) disaccoppia i router delle prenotazioni dai canali di notifica emettendo `LobbyOpenedEvent` verso `RoleMatchNotificationObserver` e `LobbyBroadcastObserver`; `SlotEventPublisher` emette `SlotFreedEvent` verso `SlotFreedNotificationObserver` per la funzione *"Avvisami se si libera"* (`POST /api/bookings/alerts`).
  2. **Strategy** (`backend/app/services/ticket_strategies.py`): `TicketImpactStrategy` elimina la duplicazione nella valutazione dei guasti (`LowImpactStrategy`, `NightBlockStrategy`, `SectorBlockStrategy`, `TotalBlockStrategy`) tra motore di disponibilità e propagazione ticket.
  3. **Factory** (`backend/app/services/pitch_factory.py`): `PitchLayoutFactory` genera automaticamente le `PitchConfig` coerenti sui sotto-intervalli `[0..100]` (`FULL_11`, `SPLIT_2X7`, `SPLIT_2X9`, `SPLIT_3X5`) tramite `POST /api/centers/pitches/{id}/apply-preset`.
  4. **Channel Strategy** (`backend/app/services/notifier.py`): `NotificationDispatcher` orchestra l'invio disaccoppiato attraverso implementazioni di `NotificationChannel` (`WebSocketChannel` e `TelegramChannel`).
* **RBAC a 3 ruoli**: `PLAYER`, `CENTER_MANAGER`, `PLATFORM_ADMIN` (approvazione affiliazione centri sulla mappa pubblica).
* **Moduli integrati in autonomia ("Sporcarsi le mani")**:
  1. **WebSocket Hub & Waitlist Slot**: sincronizzazione live degli slot, campanella notifiche in-app e avvisi *"Avvisami se si libera"* sugli slot occupati (WebSocket + Telegram al rilascio).
  2. **Open-Meteo API + Fallback MET Norway (`api.met.no`) + Leaflet** per mappa centri su Modena e suggerimento automatico di campi coperti in caso di pioggia (anche in ambienti cloud con rate-limit su IP condivisi).
  3. **Upload Media + Campo `<svg>` + Telegram Bot API** per segnalazioni geolocalizzate sul terreno e propagazione automatica (`LOW`, `NIGHT_BLOCK`, `SECTOR_BLOCK`, `TOTAL_BLOCK`).
  4. **Google Sign-In (OAuth 2.0 / GIS)** tramite `GET /api/auth/google/config` e `POST /api/auth/google` (accesso o auto-registrazione in un clic al primo login con Google, con blocco `403` su auto-registrazione `PLATFORM_ADMIN`) e componente `GoogleAuthButton.jsx`.
  5. **Durata Flessibile, Invito WhatsApp, Google Calendar & Profilo con Livello/Statistiche**: selezione durata (`1h` / `1h30` / `2h`), copia invito / condivisione WhatsApp (`MatchShareActions.jsx`), esportazione su Google Calendar (`GoogleCalendarButton.jsx`), pagina `/profile` con livello di gioco (`Principiante` / `Intermedio` / `Competitivo`) + statistiche (`GET /api/auth/me/stats`) e filtro per livello su *"Manca il Decimo"*.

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
