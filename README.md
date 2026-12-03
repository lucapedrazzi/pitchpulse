# PitchPulse

> Piattaforma web real-time per la prenotazione di campi da calcio modulari (`5`, `7`, `9`, `11`), bacheca *"Manca il Decimo"* e gestione della manutenzione impianti.  
> *Progetto individuale per il modulo di **Tecnologie Web** (AA 2026–2027).*

---

## a) Obiettivo e problema risolto

Nei centri sportivi cittadini convivono due criticità gestionali spesso scollegate:

1. **Prenotazioni di campi modulari su richiesta**: un campo regolamentare a 11 può essere fisicamente diviso in più configurazioni (es. `2 campi a 7`, `2 campi a 9`, `3 campi a 5`), ma solo previa verifica di disponibilità dell'impianto (porte mobili, reti divisorie, personale). La gestione manuale genera sovrapposizioni (*overbooking*) e rende difficile trovare gli ultimi giocatori mancanti.
2. **Manutenzione disaccoppiata dal calendario**: i guasti (torri faro fulminate, danni al sintetico, reti rotte) vengono segnalati informalmente senza impatto automatico sugli slot prenotabili.

**PitchPulse** mette in rete i centri sportivi convenzionati su una mappa cittadina, gestisce le richieste di divisione campo tramite un modello a intervalli spaziali `[0..100]`, integra una bacheca *"Manca il Decimo"* con notifiche in tempo reale e collega i ticket di guasto (con pin su mappa `<svg>` e foto) all'agibilità effettiva degli slot.

---

## b) Architettura e stack tecnologico

* **Frontend**: **React + Vite + Tailwind CSS + Leaflet** (SPA reattiva con mappa cittadina dei centri partner, calendario live e mappa `<svg>` interattiva per i guasti).
* **Backend**: **Python + FastAPI (ASGI) + SQLAlchemy**  
  * *Trade-off vs Flask (WSGI)*: scelto **FastAPI** su standard asincrono ASGI per supportare nativamente **WebSocket** persistenti (aggiornamenti calendario e centro notifiche), chiamate HTTP asincrone (`httpx`) verso API esterne e validazione automatica dei payload con **Pydantic**.
* **Database**: **PostgreSQL 16** (via Docker)  
  * *Trade-off vs NoSQL / SQLite*: scelto un RDBMS per garantire integrità referenziale tra centri, terreni fisici, configurazioni divisibili e prenotazioni, e per prevenire *race condition* tramite **transazioni ACID** e lock a livello di riga (`SELECT ... FOR UPDATE`).
* **Moduli integrati in autonomia ("Sporcarsi le mani")**:
  1. **WebSocket Hub** per sincronizzazione live degli slot e notifiche istantanee.
  2. **Open-Meteo API + Leaflet** per mappa centri e avvisi pioggia sugli slot scoperti.
  3. **Upload Media + Telegram Bot API** per invio foto dei guasti e notifiche push a gestori/capitani.

---

## c) Istruzioni di installazione e avvio (sviluppo locale)

### Prerequisiti
* **Docker Desktop** (per PostgreSQL e Adminer)
* **Python 3.11+**
* **Node.js 20+**

### 1. Avviare il database PostgreSQL con Docker
Dalla radice del repository:
```bash
docker compose up -d
```
* PostgreSQL sarà attivo su `localhost:5432` (`db: pitchpulse`, `user: pitchpulse_user`).
* **Adminer** (UI web per ispezionare il database) sarà disponibile su `http://localhost:8080`.

### 2. Avviare il Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Su Windows PowerShell:
.venv\Scripts\Activate.ps1
# Su Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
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

---

## d) Dichiarazione uso di AI

Si dichiara che per la realizzazione del presente progetto software ci si è avvalsi dell'ausilio dei seguenti strumenti di Intelligenza Artificiale Generativa:

* **Antigravity (Google DeepMind)**: utilizzato come supporto per brainstorming architetturale, analisi dei trade-off tecnologici, generazione dello scheletro iniziale del progetto e supporto allo sviluppo/documentazione.

L'architettura del software, la logica di business (modellazione dei campi modulari a intervalli `[0..100]`, flusso di approvazione divisioni, integrazione tra manutenzione e disponibilità slot) e le scelte progettuali rimangono frutto dell'elaborazione dell'autore. L'autore dichiara di aver effettuato personalmente la verifica funzionale e di sicurezza del codice presentato, assumendosi la piena e personale responsabilità del progetto.
