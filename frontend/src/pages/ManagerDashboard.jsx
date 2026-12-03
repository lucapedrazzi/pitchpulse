import { useCallback, useEffect, useState } from "react";
import { bookingsApi, centersApi, ticketsApi } from "../api/client.js";
import ModenaMap from "../components/ModenaMap.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";

export default function ManagerDashboard() {
  const { user, loading } = useAuth();
  const { lastEvent } = useLive();

  const [tab, setTab] = useState("splits");
  const [pendingSplits, setPendingSplits] = useState([]);
  const [myCenters, setMyCenters] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [managerNotes, setManagerNotes] = useState({});
  const [feedback, setFeedback] = useState({ type: "", text: "" });

  // Form nuovo centro sportivo
  const [newCenter, setNewCenter] = useState({
    name: "",
    city: "Modena",
    address: "",
    latitude: 44.635,
    longitude: 10.928,
  });

  // Form aggiunta terreno fisico per centro selezionato
  const [pitchForms, setPitchForms] = useState({});
  // Form aggiunta configurazione modulare per terreno selezionato
  const [configForms, setConfigForms] = useState({});
  // Form applicazione preset rapido (PitchLayoutFactory) per terreno selezionato
  const [presetForms, setPresetForms] = useState({});

  const loadDashboard = useCallback(async () => {
    if (!user) return;
    try {
      const [splitsData, centersData] = await Promise.all([
        bookingsApi.listPendingSplits(),
        user.role === "PLATFORM_ADMIN" ? centersApi.listAllAdmin() : centersApi.listMy(),
      ]);
      setPendingSplits(splitsData);
      setMyCenters(centersData);

      // Carica i ticket di tutti i centri gestiti
      const ticketLists = await Promise.all(
        centersData.map((c) => ticketsApi.list({ center_id: c.id }))
      );
      setTickets(ticketLists.flat());
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  }, [user]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    if (!lastEvent) return;
    if (
      lastEvent.type === "SLOT_UPDATED" ||
      lastEvent.type === "PITCH_STATUS_CHANGED" ||
      lastEvent.type === "NOTIFICATION"
    ) {
      loadDashboard();
    }
  }, [lastEvent, loadDashboard]);

  if (loading) {
    return (
      <div className="page-container">
        <p style={{ color: "var(--muted)" }}>Verifica sessione in corso...</p>
      </div>
    );
  }

  if (!user || (user.role !== "CENTER_MANAGER" && user.role !== "PLATFORM_ADMIN")) {
    return (
      <div className="page-container">
        <div className="alert alert-error">
          Accesso riservato ai Gestori di Centro Sportivo o Amministratori.
        </div>
      </div>
    );
  }

  const handleDecision = async (bookingId, approve) => {
    setFeedback({ type: "", text: "" });
    try {
      await bookingsApi.decideSplit(bookingId, approve, managerNotes[bookingId] || null);
      setFeedback({
        type: approve ? "success" : "info",
        text: approve
          ? "Divisione campo approvata e slot bloccati automaticamente!"
          : "Richiesta divisione rifiutata e giocatore notificato.",
      });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleTicketUpdate = async (ticketId, updates) => {
    try {
      await ticketsApi.update(ticketId, updates);
      setFeedback({
        type: "success",
        text: "Ticket aggiornato e agibilità campo ricalcolata in tempo reale!",
      });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleCreateCenter = async (e) => {
    e.preventDefault();
    try {
      await centersApi.create({
        ...newCenter,
        latitude: Number(newCenter.latitude),
        longitude: Number(newCenter.longitude),
      });
      setNewCenter({
        name: "",
        city: "Modena",
        address: "",
        latitude: 44.635,
        longitude: 10.928,
      });
      setFeedback({
        type: "success",
        text:
          user.role === "PLATFORM_ADMIN"
            ? "Centro registrato e subito approvato sulla mappa cittadina!"
            : "Centro registrato! In attesa di approvazione collaborazione dall'Admin Rete.",
      });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleCreatePitch = async (e, centerId) => {
    e.preventDefault();
    const f = pitchForms[centerId] || {
      name: "",
      surface_type: "SYNTHETIC",
      is_covered: false,
      has_lighting: true,
    };
    try {
      await centersApi.createPitch(centerId, f);
      setPitchForms((prev) => ({
        ...prev,
        [centerId]: { name: "", surface_type: "SYNTHETIC", is_covered: false, has_lighting: true },
      }));
      setFeedback({ type: "success", text: "Nuovo terreno aggiunto al centro!" });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleCreateConfig = async (e, pitchId) => {
    e.preventDefault();
    const f = configForms[pitchId] || {
      label: "",
      format: 7,
      split_group: "SPLIT_2X7",
      zone_start: 0,
      zone_end: 50,
      requires_approval: true,
      price_per_hour: 75,
    };
    try {
      await centersApi.createConfig(pitchId, {
        ...f,
        format: Number(f.format),
        zone_start: Number(f.zone_start),
        zone_end: Number(f.zone_end),
        price_per_hour: Number(f.price_per_hour),
      });
      setConfigForms((prev) => ({ ...prev, [pitchId]: undefined }));
      setFeedback({ type: "success", text: "Configurazione campo aggiunta!" });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleToggleConfigActive = async (cfg) => {
    try {
      await centersApi.updateConfig(cfg.id, { is_active: !cfg.is_active });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleDeleteConfig = async (cfgId) => {
    try {
      await centersApi.deleteConfig(cfgId);
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleDeletePitch = async (pitchId) => {
    try {
      await centersApi.deletePitch(pitchId);
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleApplyPreset = async (e, pitchId) => {
    e.preventDefault();
    const p = presetForms[pitchId] || {
      split_group: "SPLIT_2X7",
      price_per_hour: 75,
    };
    try {
      const created = await centersApi.applyPreset(pitchId, {
        split_group: p.split_group,
        price_per_hour: Number(p.price_per_hour),
      });
      setFeedback({
        type: "success",
        text: `Preset applicato tramite Factory: generate ${created.length} configurazioni!`,
      });
      loadDashboard();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Area Gestore Centro Sportivo</h1>
          <p className="page-subtitle">
            Approva le divisioni campo su richiesta, gestisci la manutenzione e configura i tuoi terreni.
          </p>
        </div>
      </div>

      <div className="tabs">
        <button
          type="button"
          className={`tab-btn ${tab === "splits" ? "active" : ""}`}
          onClick={() => setTab("splits")}
        >
          Richieste Divisione ({pendingSplits.length})
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "tickets" ? "active" : ""}`}
          onClick={() => setTab("tickets")}
        >
          Manutenzione Impianti ({tickets.length})
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "centers" ? "active" : ""}`}
          onClick={() => setTab("centers")}
        >
          I Miei Centri &amp; Campi ({myCenters.length})
        </button>
      </div>

      {feedback.text && <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>}

      {/* TAB 1: Richieste Divisione Campo */}
      {tab === "splits" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.9rem" }}>
          {pendingSplits.length === 0 ? (
            <div className="card">
              <p style={{ color: "var(--muted)" }}>
                Nessuna richiesta di divisione campo in attesa di approvazione.
              </p>
            </div>
          ) : (
            pendingSplits.map((req) => (
              <div key={req.id} className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">
                      {req.center_name} · {req.pitch_config_label}
                    </h3>
                    <div style={{ fontSize: "0.86rem", color: "var(--muted)" }}>
                      Richiesta da <strong>{req.organizer_name}</strong> ·{" "}
                      {new Date(req.start_time).toLocaleString("it-IT", {
                        day: "2-digit",
                        month: "2-digit",
                        hour: "2-digit",
                        minute: "2-digit",
                        timeZone: "UTC",
                      })}{" "}
                      UTC
                    </div>
                  </div>
                  <span className="badge badge-amber">In attesa di conferma</span>
                </div>
                {req.notes && (
                  <p style={{ fontSize: "0.86rem", color: "var(--muted)", marginBottom: "0.65rem" }}>
                    Note: {req.notes}
                  </p>
                )}
                <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "center" }}>
                  <input
                    type="text"
                    className="form-control"
                    style={{ maxWidth: "320px" }}
                    placeholder="Nota opzionale in caso di rifiuto..."
                    value={managerNotes[req.id] || ""}
                    onChange={(e) =>
                      setManagerNotes((prev) => ({ ...prev, [req.id]: e.target.value }))
                    }
                  />
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => handleDecision(req.id, true)}
                  >
                    Approva Divisione
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => handleDecision(req.id, false)}
                  >
                    Rifiuta
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 2: Gestione Manutenzione */}
      {tab === "tickets" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.9rem" }}>
          {tickets.length === 0 ? (
            <div className="card">
              <p style={{ color: "var(--muted)" }}>Nessun ticket presente sui tuoi impianti.</p>
            </div>
          ) : (
            tickets.map((t) => (
              <div key={t.id} className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">
                      {t.center_name} · {t.physical_pitch_name}
                    </h3>
                    <strong>{t.title}</strong>
                    <div style={{ fontSize: "0.84rem", color: "var(--muted)" }}>
                      {t.description} (SVG: X={t.coord_x}%, Y={t.coord_y}%)
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                    <select
                      className="form-control"
                      style={{ width: "auto" }}
                      value={t.severity}
                      onChange={(e) => handleTicketUpdate(t.id, { severity: e.target.value })}
                    >
                      <option value="LOW">LOW (Solo avviso)</option>
                      <option value="NIGHT_BLOCK">NIGHT_BLOCK (Stop Serale)</option>
                      <option value="SECTOR_BLOCK">SECTOR_BLOCK (Stop Settore)</option>
                      <option value="TOTAL_BLOCK">TOTAL_BLOCK (Stop Totale)</option>
                    </select>
                    <select
                      className="form-control"
                      style={{ width: "auto" }}
                      value={t.status}
                      onChange={(e) => handleTicketUpdate(t.id, { status: e.target.value })}
                    >
                      <option value="OPEN">OPEN</option>
                      <option value="IN_PROGRESS">IN_PROGRESS</option>
                      <option value="RESOLVED">RESOLVED</option>
                    </select>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 3: CRUD Centri, Terreni & Configurazioni */}
      {tab === "centers" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Registra Nuovo Centro Sportivo su Modena</h2>
            </div>
            <div className="grid-2">
              <form onSubmit={handleCreateCenter}>
                <div className="form-group">
                  <label className="form-label">Nome Centro Sportivo</label>
                  <input
                    type="text"
                    className="form-control"
                    required
                    minLength={2}
                    value={newCenter.name}
                    onChange={(e) => setNewCenter((c) => ({ ...c, name: e.target.value }))}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Indirizzo completo</label>
                  <input
                    type="text"
                    className="form-control"
                    required
                    minLength={5}
                    value={newCenter.address}
                    onChange={(e) => setNewCenter((c) => ({ ...c, address: e.target.value }))}
                  />
                </div>
                <div className="grid-2" style={{ gap: "0.6rem" }}>
                  <div className="form-group">
                    <label className="form-label">Latitudine</label>
                    <input
                      type="number"
                      step="0.00001"
                      required
                      min={-90}
                      max={90}
                      className="form-control"
                      value={newCenter.latitude}
                      onChange={(e) =>
                        setNewCenter((c) => ({ ...c, latitude: e.target.value }))
                      }
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Longitudine</label>
                    <input
                      type="number"
                      step="0.00001"
                      required
                      min={-180}
                      max={180}
                      className="form-control"
                      value={newCenter.longitude}
                      onChange={(e) =>
                        setNewCenter((c) => ({ ...c, longitude: e.target.value }))
                      }
                    />
                  </div>
                </div>
                <button type="submit" className="btn btn-primary">
                  Invia Richiesta Collaborazione
                </button>
              </form>

              <div>
                <p className="form-label" style={{ marginBottom: "0.4rem" }}>
                  Clicca sulla mappa per impostare le coordinate esatte:
                </p>
                <ModenaMap
                  centers={myCenters}
                  pickMode
                  pickedCoords={
                    newCenter.latitude !== "" &&
                    newCenter.longitude !== "" &&
                    Number.isFinite(Number(newCenter.latitude)) &&
                    Number.isFinite(Number(newCenter.longitude))
                      ? {
                          latitude: Number(newCenter.latitude),
                          longitude: Number(newCenter.longitude),
                        }
                      : null
                  }
                  onPickCoords={(coords) =>
                    setNewCenter((c) => ({
                      ...c,
                      latitude: coords.latitude,
                      longitude: coords.longitude,
                    }))
                  }
                  height="250px"
                />
              </div>
            </div>
          </div>

          {myCenters.map((center) => {
            const pForm = pitchForms[center.id] || {
              name: "",
              surface_type: "SYNTHETIC",
              is_covered: false,
              has_lighting: true,
            };

            return (
              <div key={center.id} className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">{center.name}</h3>
                    <div style={{ fontSize: "0.84rem", color: "var(--muted)" }}>
                      {center.address}
                    </div>
                  </div>
                  <span
                    className={`badge ${
                      center.partnership_status === "APPROVED"
                        ? "badge-green"
                        : center.partnership_status === "PENDING"
                          ? "badge-amber"
                          : "badge-red"
                    }`}
                  >
                    {center.partnership_status}
                  </span>
                </div>

                {/* Terreni esistenti */}
                <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem", marginBottom: "1rem" }}>
                  {(center.physical_pitches || []).map((pitch) => {
                    const cForm = configForms[pitch.id] || {
                      label: "",
                      format: 7,
                      split_group: "SPLIT_2X7",
                      zone_start: 0,
                      zone_end: 50,
                      requires_approval: true,
                      price_per_hour: 75,
                    };

                    return (
                      <div key={pitch.id} className="card-subtle">
                        <div className="card-header" style={{ marginBottom: "0.5rem" }}>
                          <div>
                            <strong>{pitch.name}</strong> ·{" "}
                            <span style={{ fontSize: "0.82rem", color: "var(--muted)" }}>
                              {pitch.surface_type} · {pitch.is_covered ? "Coperto" : "Scoperto"}
                            </span>
                          </div>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => handleDeletePitch(pitch.id)}
                          >
                            Elimina Terreno
                          </button>
                        </div>

                        {/* Configurazioni */}
                        <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem", marginBottom: "0.7rem" }}>
                          {(pitch.configs || []).map((cfg) => (
                            <div
                              key={cfg.id}
                              style={{
                                display: "flex",
                                justifyContent: "space-between",
                                alignItems: "center",
                                gap: "0.5rem",
                                padding: "0.4rem 0.6rem",
                                background: "var(--bg)",
                                borderRadius: "6px",
                                fontSize: "0.84rem",
                                flexWrap: "wrap",
                              }}
                            >
                              <span>
                                <strong>{cfg.label}</strong> (a {cfg.format}, {cfg.split_group},
                                zona [{cfg.zone_start}–{cfg.zone_end}], €{cfg.price_per_hour}/h)
                              </span>
                              <div style={{ display: "flex", gap: "0.4rem" }}>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => handleToggleConfigActive(cfg)}
                                >
                                  {cfg.is_active ? "Disattiva" : "Riattiva"}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-danger btn-sm"
                                  onClick={() => handleDeleteConfig(cfg.id)}
                                >
                                  Elimina
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>

                        {/* Applica Preset Modulare (PitchLayoutFactory) */}
                        <form
                          onSubmit={(e) => handleApplyPreset(e, pitch.id)}
                          style={{
                            display: "flex",
                            gap: "0.45rem",
                            flexWrap: "wrap",
                            alignItems: "center",
                            marginBottom: "0.65rem",
                            padding: "0.5rem",
                            borderRadius: "8px",
                            background: "rgba(16, 185, 129, 0.08)",
                            border: "1px dashed rgba(16, 185, 129, 0.35)",
                          }}
                        >
                          <span style={{ fontSize: "0.8rem", fontWeight: 700, color: "var(--primary)" }}>
                            Preset rapido (Factory):
                          </span>
                          <select
                            className="form-control"
                            style={{ width: "210px" }}
                            value={(presetForms[pitch.id] || {}).split_group || "SPLIT_2X7"}
                            onChange={(e) =>
                              setPresetForms((prev) => ({
                                ...prev,
                                [pitch.id]: {
                                  split_group: e.target.value,
                                  price_per_hour: (prev[pitch.id] || {}).price_per_hour ?? 75,
                                },
                              }))
                            }
                          >
                            <option value="FULL_11">Intero a 11 (0–100)</option>
                            <option value="SPLIT_2X7">Divisione 2×7 su richiesta</option>
                            <option value="SPLIT_2X9">Divisione 2×9 su richiesta</option>
                            <option value="SPLIT_3X5">Divisione 3×5 su richiesta</option>
                            <option value="SINGLE_7">Singolo a 7</option>
                            <option value="SINGLE_5">Singolo a 5</option>
                          </select>
                          <input
                            type="number"
                            required
                            step="0.5"
                            min={1}
                            title="Prezzo €/h per sotto-campo"
                            className="form-control"
                            style={{ width: "90px" }}
                            value={(presetForms[pitch.id] || {}).price_per_hour ?? 75}
                            onChange={(e) =>
                              setPresetForms((prev) => ({
                                ...prev,
                                [pitch.id]: {
                                  split_group: (prev[pitch.id] || {}).split_group || "SPLIT_2X7",
                                  price_per_hour: e.target.value,
                                },
                              }))
                            }
                          />
                          <button type="submit" className="btn btn-secondary btn-sm">
                            Applica Preset
                          </button>
                        </form>

                        {/* Aggiungi configurazione */}
                        <form
                          onSubmit={(e) => handleCreateConfig(e, pitch.id)}
                          style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", alignItems: "center" }}
                        >
                          <input
                            type="text"
                            placeholder="Etichetta (es. Metà Nord a 7)"
                            className="form-control"
                            style={{ flex: "2 1 180px" }}
                            required
                            minLength={2}
                            value={cForm.label}
                            onChange={(e) =>
                              setConfigForms((prev) => ({
                                ...prev,
                                [pitch.id]: { ...cForm, label: e.target.value },
                              }))
                            }
                          />
                          <select
                            className="form-control"
                            style={{ width: "85px" }}
                            value={cForm.format}
                            onChange={(e) =>
                              setConfigForms((prev) => ({
                                ...prev,
                                [pitch.id]: { ...cForm, format: e.target.value },
                              }))
                            }
                          >
                            <option value="5">a 5</option>
                            <option value="7">a 7</option>
                            <option value="9">a 9</option>
                            <option value="11">a 11</option>
                          </select>
                          <select
                            className="form-control"
                            style={{ width: "130px" }}
                            value={cForm.split_group}
                            onChange={(e) =>
                              setConfigForms((prev) => ({
                                ...prev,
                                [pitch.id]: { ...cForm, split_group: e.target.value },
                              }))
                            }
                          >
                            <option value="FULL_11">FULL_11</option>
                            <option value="SPLIT_2X7">SPLIT_2X7</option>
                            <option value="SPLIT_2X9">SPLIT_2X9</option>
                            <option value="SPLIT_3X5">SPLIT_3X5</option>
                            <option value="SINGLE_7">SINGLE_7</option>
                            <option value="SINGLE_5">SINGLE_5</option>
                          </select>
                          <input
                            type="number"
                            required
                            min={0}
                            max={99}
                            title="zone_start"
                            className="form-control"
                            style={{ width: "68px" }}
                            value={cForm.zone_start}
                            onChange={(e) =>
                              setConfigForms((prev) => ({
                                ...prev,
                                [pitch.id]: { ...cForm, zone_start: e.target.value },
                              }))
                            }
                          />
                          <input
                            type="number"
                            required
                            min={1}
                            max={100}
                            title="zone_end"
                            className="form-control"
                            style={{ width: "68px" }}
                            value={cForm.zone_end}
                            onChange={(e) =>
                              setConfigForms((prev) => ({
                                ...prev,
                                [pitch.id]: { ...cForm, zone_end: e.target.value },
                              }))
                            }
                          />
                          <input
                            type="number"
                            required
                            step="0.5"
                            min={1}
                            title="Prezzo €/h"
                            className="form-control"
                            style={{ width: "80px" }}
                            value={cForm.price_per_hour}
                            onChange={(e) =>
                              setConfigForms((prev) => ({
                                ...prev,
                                [pitch.id]: { ...cForm, price_per_hour: e.target.value },
                              }))
                            }
                          />
                          <label style={{ fontSize: "0.78rem", display: "flex", gap: "4px", alignItems: "center" }}>
                            <input
                              type="checkbox"
                              checked={cForm.requires_approval}
                              onChange={(e) =>
                                setConfigForms((prev) => ({
                                  ...prev,
                                  [pitch.id]: { ...cForm, requires_approval: e.target.checked },
                                }))
                              }
                            />
                            Su richiesta
                          </label>
                          <button type="submit" className="btn btn-primary btn-sm">
                            + Config
                          </button>
                        </form>
                      </div>
                    );
                  })}
                </div>

                {/* Aggiungi Terreno Fisico */}
                <form
                  onSubmit={(e) => handleCreatePitch(e, center.id)}
                  style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}
                >
                  <input
                    type="text"
                    className="form-control"
                    style={{ flex: "1 1 200px" }}
                    placeholder="Nome nuovo terreno (es. Campo C a 5)"
                    required
                    minLength={2}
                    value={pForm.name}
                    onChange={(e) =>
                      setPitchForms((prev) => ({
                        ...prev,
                        [center.id]: { ...pForm, name: e.target.value },
                      }))
                    }
                  />
                  <select
                    className="form-control"
                    style={{ width: "140px" }}
                    value={pForm.surface_type}
                    onChange={(e) =>
                      setPitchForms((prev) => ({
                        ...prev,
                        [center.id]: { ...pForm, surface_type: e.target.value },
                      }))
                    }
                  >
                    <option value="SYNTHETIC">Sintetico</option>
                    <option value="NATURAL">Erba Naturale</option>
                    <option value="INDOOR">Indoor</option>
                  </select>
                  <label style={{ fontSize: "0.84rem", display: "flex", gap: "4px", alignItems: "center" }}>
                    <input
                      type="checkbox"
                      checked={pForm.is_covered}
                      onChange={(e) =>
                        setPitchForms((prev) => ({
                          ...prev,
                          [center.id]: { ...pForm, is_covered: e.target.checked },
                        }))
                      }
                    />
                    Coperto
                  </label>
                  <button type="submit" className="btn btn-secondary btn-sm">
                    + Aggiungi Terreno
                  </button>
                </form>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
