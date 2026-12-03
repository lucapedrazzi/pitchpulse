import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CloudRain, Sun, Umbrella } from "lucide-react";
import { bookingsApi, centersApi, weatherApi } from "../api/client.js";
import BookingModal from "../components/BookingModal.jsx";
import ModenaMap from "../components/ModenaMap.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";

function getTomorrowIso() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export default function ExplorePage() {
  const { user } = useAuth();
  const { lastEvent } = useLive();
  const navigate = useNavigate();

  const [centers, setCenters] = useState([]);
  const [selectedCenterId, setSelectedCenterId] = useState(null);
  const [formatFilter, setFormatFilter] = useState("");
  const [coveredFilter, setCoveredFilter] = useState("");
  const [targetDate, setTargetDate] = useState(getTomorrowIso);

  const [availability, setAvailability] = useState([]);
  const [weather, setWeather] = useState(null);
  const [loadingCenters, setLoadingCenters] = useState(true);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const [modalTarget, setModalTarget] = useState(null);

  const loadCenters = useCallback(async () => {
    setLoadingCenters(true);
    setError("");
    try {
      const data = await centersApi.listApproved({
        format: formatFilter,
        is_covered: coveredFilter,
      });
      setCenters(data);
      setSelectedCenterId((prev) => {
        if (data.length === 0) return null;
        if (prev && data.some((c) => c.id === prev)) return prev;
        return data[0].id;
      });
    } catch (err) {
      setError(err.message || "Errore nel caricamento dei centri sportivi.");
    } finally {
      setLoadingCenters(false);
    }
  }, [formatFilter, coveredFilter]);

  useEffect(() => {
    loadCenters();
  }, [loadCenters]);

  const loadCenterSchedule = useCallback(async () => {
    if (!selectedCenterId || !targetDate) {
      setAvailability([]);
      setWeather(null);
      return;
    }
    setLoadingSlots(true);
    setError("");
    try {
      const [availData, weatherData] = await Promise.all([
        bookingsApi.getAvailability(selectedCenterId, targetDate),
        weatherApi.getForCenter(selectedCenterId, targetDate).catch(() => null),
      ]);
      setAvailability(availData);
      setWeather(weatherData);
    } catch (err) {
      setError(err.message || "Errore nel caricamento della disponibilità.");
      setAvailability([]);
    } finally {
      setLoadingSlots(false);
    }
  }, [selectedCenterId, targetDate]);

  useEffect(() => {
    loadCenterSchedule();
  }, [loadCenterSchedule]);

  // Aggiornamento automatico in tempo reale quando arrivano eventi WebSocket
  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === "SLOT_UPDATED" || lastEvent.type === "PITCH_STATUS_CHANGED") {
      loadCenterSchedule();
      if (lastEvent.type === "PITCH_STATUS_CHANGED") {
        loadCenters();
      }
    }
  }, [lastEvent, loadCenterSchedule, loadCenters]);

  const selectedCenter = centers.find((c) => c.id === selectedCenterId) || null;

  const visibleAvailability = availability.filter((cfg) => {
    if (formatFilter && cfg.format !== Number(formatFilter)) return false;
    if (coveredFilter === "true" && !cfg.is_covered) return false;
    if (coveredFilter === "false" && cfg.is_covered) return false;
    return true;
  });

  const handleSlotClick = (cfg, slot) => {
    if (slot.status !== "AVAILABLE") return;
    if (!user) {
      navigate("/auth");
      return;
    }
    setModalTarget({ cfg, slot });
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Campi Modulari a Modena</h1>
          <p className="page-subtitle">
            Esplora i centri partner, controlla il meteo e prenota campi a 5, 7, 9 o 11 in tempo reale.
          </p>
        </div>
      </div>

      {/* Barra Filtri */}
      <div className="card filters-bar">
        <div className="form-group" style={{ marginBottom: 0, minWidth: "150px" }}>
          <label className="form-label">Formato</label>
          <select
            className="form-control"
            value={formatFilter}
            onChange={(e) => setFormatFilter(e.target.value)}
          >
            <option value="">Tutti (5 / 7 / 9 / 11)</option>
            <option value="5">Calcio a 5</option>
            <option value="7">Calcio a 7</option>
            <option value="9">Calcio a 9</option>
            <option value="11">Calcio a 11</option>
          </select>
        </div>

        <div className="form-group" style={{ marginBottom: 0, minWidth: "150px" }}>
          <label className="form-label">Copertura</label>
          <select
            className="form-control"
            value={coveredFilter}
            onChange={(e) => setCoveredFilter(e.target.value)}
          >
            <option value="">Tutti i campi</option>
            <option value="true">Solo Coperti</option>
            <option value="false">Solo Scoperti</option>
          </select>
        </div>

        <div className="form-group" style={{ marginBottom: 0, minWidth: "170px" }}>
          <label className="form-label">Data partita</label>
          <input
            type="date"
            required
            className="form-control"
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value || getTomorrowIso())}
          />
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {feedback && (
        <div className="alert alert-success" style={{ display: "flex", justifyContent: "space-between" }}>
          <span>{feedback}</span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setFeedback("")}
          >
            Chiudi
          </button>
        </div>
      )}

      {/* Mappa + Elenco Centri */}
      <div className="grid-2" style={{ marginBottom: "1.5rem" }}>
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Mappa Centri Partner (Modena)</h2>
            <span className="badge badge-gray">{centers.length} centri attivi</span>
          </div>
          <ModenaMap
            centers={centers}
            selectedCenterId={selectedCenterId}
            onSelectCenter={setSelectedCenterId}
            height="340px"
          />
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Impianti Selezionabili</h2>
          </div>
          {loadingCenters ? (
            <p style={{ color: "var(--muted)" }}>Caricamento centri...</p>
          ) : centers.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              Nessun centro corrisponde ai filtri selezionati.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.7rem", maxHeight: "340px", overflowY: "auto" }}>
              {centers.map((center) => {
                const pitches = center.physical_pitches || [];
                const hasMaint = pitches.some((p) => p.status === "MAINTENANCE");
                const hasLight = pitches.some((p) => p.status === "LIGHTING_FAULT");
                return (
                  <div
                    key={center.id}
                    className={`card-subtle center-item ${
                      center.id === selectedCenterId ? "selected" : ""
                    }`}
                    onClick={() => setSelectedCenterId(center.id)}
                  >
                    <div className="card-header" style={{ marginBottom: "0.3rem" }}>
                      <strong>{center.name}</strong>
                      {hasMaint ? (
                        <span className="badge badge-red">Manutenzione</span>
                      ) : hasLight ? (
                        <span className="badge badge-amber">Guasto Fari</span>
                      ) : (
                        <span className="badge badge-green">Operativo</span>
                      )}
                    </div>
                    <div style={{ fontSize: "0.84rem", color: "var(--muted)" }}>
                      {center.address}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Dettaglio Meteo & Griglia Oraria */}
      {selectedCenter && (
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">{selectedCenter.name} — Disponibilità {targetDate}</h2>
              <p style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
                Clicca uno slot verde per prenotare (le divisioni del campo a 11 richiedono conferma del gestore).
              </p>
            </div>
          </div>

          {/* Barra Meteo Open-Meteo */}
          {weather && weather.available && (
            <div style={{ marginBottom: "1.1rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.5rem", fontSize: "0.88rem" }}>
                {weather.has_rain_risk ? <CloudRain size={16} color="#38bdf8" /> : <Sun size={16} color="#facc15" />}
                <strong>Previsioni Open-Meteo</strong>
                {weather.cached && <span className="badge badge-gray">Cache 30m</span>}
              </div>

              <div className="weather-strip">
                {weather.hours.map((h) => (
                  <div key={h.hour} className={`weather-pill ${h.rain_risk ? "rain" : ""}`}>
                    <div style={{ fontWeight: 700 }}>{String(h.hour).padStart(2, "0")}:00 UTC</div>
                    <div>{h.temperature_c.toFixed(0)}°C · {h.precipitation_probability}%</div>
                    <div style={{ color: "var(--muted)", fontSize: "0.72rem" }}>{h.weather_label}</div>
                  </div>
                ))}
              </div>

              {weather.has_rain_risk && weather.covered_alternatives.length > 0 && (
                <div className="alert alert-info" style={{ marginTop: "0.75rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginBottom: "0.4rem" }}>
                    <Umbrella size={16} />
                    <strong>Rischio pioggia previsto! Alternative coperte disponibili a Modena:</strong>
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                    {weather.covered_alternatives.map((alt) => (
                      <button
                        key={alt.pitch_config_id}
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => {
                          setFormatFilter("");
                          setCoveredFilter("");
                          setSelectedCenterId(alt.center_id);
                        }}
                      >
                        {alt.center_name} · {alt.label} (€{alt.price_per_hour}/h)
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {loadingSlots ? (
            <p style={{ color: "var(--muted)" }}>Calcolo disponibilità in corso...</p>
          ) : visibleAvailability.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              Nessuna configurazione attiva per i filtri scelti in questo impianto.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
              {visibleAvailability.map((cfg) => (
                <div key={cfg.pitch_config_id} className="card-subtle">
                  <div className="card-header" style={{ marginBottom: "0.3rem" }}>
                    <div>
                      <strong>{cfg.label}</strong>
                      <span style={{ marginLeft: "0.6rem", fontSize: "0.84rem", color: "var(--muted)" }}>
                        ({cfg.physical_pitch_name})
                      </span>
                    </div>
                    <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                      <span className="badge badge-blue">Calcio a {cfg.format}</span>
                      <span className={`badge ${cfg.is_covered ? "badge-green" : "badge-gray"}`}>
                        {cfg.is_covered ? "Coperto" : "Scoperto"}
                      </span>
                      {cfg.requires_approval ? (
                        <span className="badge badge-amber">Divisione su richiesta</span>
                      ) : (
                        <span className="badge badge-green">Conferma immediata</span>
                      )}
                      <span className="badge badge-gray">€{cfg.price_per_hour.toFixed(0)}/h</span>
                    </div>
                  </div>

                  <div className="slot-grid">
                    {cfg.slots.map((slot) => {
                      const hourLabel = new Date(slot.start_time).toLocaleTimeString("it-IT", {
                        hour: "2-digit",
                        minute: "2-digit",
                        timeZone: "UTC",
                      });
                      const cssClass =
                        slot.status === "AVAILABLE"
                          ? "available"
                          : slot.status === "PENDING_APPROVAL"
                            ? "pending"
                            : "unavailable";
                      return (
                        <button
                          key={slot.start_time}
                          type="button"
                          className={`slot-btn ${cssClass}`}
                          title={slot.reason || "Slot disponibile — clicca per prenotare"}
                          disabled={slot.status !== "AVAILABLE"}
                          onClick={() => handleSlotClick(cfg, slot)}
                        >
                          <div>{hourLabel} UTC</div>
                          <div style={{ fontSize: "0.7rem", fontWeight: 500 }}>
                            {slot.status === "AVAILABLE"
                              ? "Libero"
                              : slot.status === "PENDING_APPROVAL"
                                ? "In attesa"
                                : "Occupato"}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {modalTarget && selectedCenter && (
        <BookingModal
          center={selectedCenter}
          configAvailability={modalTarget.cfg}
          slot={modalTarget.slot}
          onClose={() => setModalTarget(null)}
          onSuccess={(created) => {
            setModalTarget(null);
            setFeedback(
              created.status === "PENDING_APPROVAL"
                ? `Richiesta di divisione inviata al gestore per ${created.pitch_config_label}!`
                : `Prenotazione confermata per ${created.pitch_config_label}!`
            );
            loadCenterSchedule();
          }}
        />
      )}
    </div>
  );
}
