# PitchPulse — Linee guida di progetto per l'Agente

Questo file definisce le convenzioni e i vincoli del progetto **PitchPulse** (tesina individuale per l'esame di **Tecnologie Web — AA 2026-2027**).

## 1. Principi di sviluppo (Vincoli d'Esame)
- **Codice chiaro e difendibile all'orale**: scrivere codice Python e React lineare, modulare, leggibile e ben strutturato. Evitare astrazioni superflue o "magie" difficili da spiegare durante la discussione di 10 minuti.
- **Documentazione in italiano**: docstring brevi sulle funzioni/classi principali e commenti mirati sul *perché* delle scelte architetturali (trade-off, lock SQL, async).
- **Trasparenza AI**: mantenere aggiornata la sezione *Dichiarazione uso di AI* in `README.md` come richiesto dal bando.
- **Presentazione finale**: la presentazione (max 10 minuti, PDF/PPT) andrà salvata in `slides/`.

## 2. Regole di Dominio Applicativo
- **Città di riferimento**: **Modena** (dati dimostrativi realistici centrati su CUS Modena e polisportive cittadine).
- **Nessun arbitro in piattaforma**: la gestione arbitrale resta completamente esterna all'app.
- **Affiliazione centri**: più centri sportivi sulla mappa cittadina; visibili pubblicamente solo se `partnership_status == APPROVED` (approvati da `PLATFORM_ADMIN`).
- **Campi modulari (`5`, `7`, `9`, `11`)**: un `PhysicalPitch` a 11 può esporre più `PitchConfig` con intervalli spaziali `[zone_start, zone_end]` in `0..100`. Le configurazioni divise hanno `requires_approval = True` e richiedono conferma del `CENTER_MANAGER`.
- **Concorrenza**: le prenotazioni e le approvazioni devono controllare conflitti sugli intervalli sovrapposti usando transazioni SQL (`SELECT ... FOR UPDATE`).
- **Bacheca *"Manca il Decimo"***: gli organizzatori possono aprire posti mancanti su una prenotazione; l'adesione genera notifiche live (WebSocket + tabella `notifications` + Telegram opzionale).
- **Manutenzione**: ticket guasti con coordinate `(coord_x, coord_y)` su mappa `<svg>` del campo e propagazione dell'inagibilità (`LOW`, `NIGHT_BLOCK`, `SECTOR_BLOCK`, `TOTAL_BLOCK`).

## 3. Stack & Ambiente Locale (Windows)
- **Backend**: `backend/` — Python 3.12+, FastAPI (ASGI), SQLAlchemy 2.0, Pydantic v2, `bcrypt`, `pyjwt`, `httpx`, `pytest` (`backend/tests/`).
- **Frontend**: `frontend/` — React 18 + Vite (porta `5173`), Leaflet, Lucide Icons, CSS Custom Design System (`src/index.css`).
- **Database & CI**: PostgreSQL 16 + Adminer gestiti via `docker-compose.yml` (`localhost:5432` e `http://localhost:8080`); workflow CI in `.github/workflows/ci.yml`.
- **Shell**: su Windows PowerShell 5.1 usare `;` invece di `&&` per concatenare comandi.
