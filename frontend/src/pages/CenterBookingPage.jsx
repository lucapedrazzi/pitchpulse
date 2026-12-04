import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Map as MapIcon, MapPin } from "lucide-react";
import { bookingsApi, centersApi, weatherApi } from "../api/client.js";
import { SlotWeatherBox, WeatherForecastCard } from "../components/WeatherWidget.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";
import { formatDateTimeRome, formatTimeRome } from "../utils/datetime.js";

function getLocalDateIso(offsetDays = 1) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export default function CenterBookingPage() {
  const { centerId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { lastEvent } = useLive();

  const tomorrowIso = getLocalDateIso(1);
  const afterTomorrowIso = getLocalDateIso(2);
  const initialDate = searchParams.get("date") || tomorrowIso;

  const [center, setCenter] = useState(null);
  const [targetDate, setTargetDate] = useState(initialDate);
  const [formatFilter, setFormatFilter] = useState("");
  const [coveredFilter, setCoveredFilter] = useState("");
  const [availability, setAvailability] = useState([]);
  const [weather, setWeather] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  // Stato prenotazione inline sullo slot selezionato
  const [selected, setSelected] = useState(null); // { cfg, slot }
  const [openLobby, setOpenLobby] = useState(false);
  const [missingPlayers, setMissingPlayers] = useState(1);
  const [neededPosition, setNeededPosition] = useState("PORTIERE");
  const [neededRoles, setNeededRoles] = useState("1 Portiere");
  const [pricePerPlayer, setPricePerPlayer] = useState(5);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [bookingError, setBookingError] = useState("");

  const confirmRef = useRef(null);

  const loadCenterAndSchedule = useCallback(async () => {
    if (!centerId || !targetDate) return;
    setLoading(true);
    setError("");
    try {
      const [centerData, availData, weatherData] = await Promise.all([
        centersApi.getDetail(centerId),
        bookingsApi.getAvailability(centerId, targetDate),
        weatherApi.getForCenter(centerId, targetDate).catch(() => null),
      ]);
      setCenter(centerData);
      setAvailability(availData);
      setWeather(weatherData);
    } catch (err) {
      setError(err.message || "Errore nel caricamento del centro sportivo.");
    } finally {
      setLoading(false);
    }
  }, [centerId, targetDate]);

  useEffect(() => {
    setFormatFilter("");
    setCoveredFilter("");
  }, [centerId]);

  useEffect(() => {
    setSelected(null);
    loadCenterAndSchedule();
  }, [loadCenterAndSchedule]);

  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === "SLOT_UPDATED" || lastEvent.type === "PITCH_STATUS_CHANGED") {
      loadCenterAndSchedule();
    }
  }, [lastEvent, loadCenterAndSchedule]);

  const changeDate = (nextDate) => {
    const clean = nextDate || tomorrowIso;
    setTargetDate(clean);
    setSearchParams({ date: clean }, { replace: true });
  };

  const handleSelectSlot = (cfg, slot) => {
    if (slot.status !== "AVAILABLE") return;
    setSelected({ cfg, slot });
    setBookingError("");
    setFeedback("");
    setPricePerPlayer(Number((cfg.price_per_hour / (cfg.format * 2)).toFixed(1)));
    setTimeout(() => {
      confirmRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 50);
  };

  const handleConfirmBooking = async (e) => {
    e.preventDefault();
    if (!user) {
      navigate("/auth");
      return;
    }
    if (!selected) return;

    setSubmitting(true);
    setBookingError("");
    try {
      const created = await bookingsApi.create({
        pitch_config_id: selected.cfg.pitch_config_id,
        start_time: selected.slot.start_time,
        end_time: selected.slot.end_time,
        open_lobby: openLobby,
        missing_players: openLobby ? Number(missingPlayers) : 0,
        needed_position: openLobby ? neededPosition : "ANY",
        needed_roles: openLobby ? neededRoles : null,
        price_per_player: openLobby ? Number(pricePerPlayer) : null,
        notes: notes || null,
      });
      setSelected(null);
      setNotes("");
      setFeedback(
        created.status === "PENDING_APPROVAL"
          ? `Richiesta di divisione inviata al gestore per ${created.pitch_config_label}!`
          : `Prenotazione confermata per ${created.pitch_config_label}!`
      );
      loadCenterAndSchedule();
    } catch (err) {
      setBookingError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const availableFormats = Array.from(new Set(availability.map((cfg) => cfg.format))).sort(
    (a, b) => a - b
  );
  const hasCovered = availability.some((cfg) => cfg.is_covered);
  const hasUncovered = availability.some((cfg) => !cfg.is_covered);

  const visibleAvailability = availability.filter((cfg) => {
    if (formatFilter && cfg.format !== Number(formatFilter)) return false;
    if (coveredFilter === "true" && !cfg.is_covered) return false;
    if (coveredFilter === "false" && cfg.is_covered) return false;
    return true;
  });

  // Previsione meteo esatta per l'ora dello slot selezionato
  const selectedHourWeather =
    selected && weather?.available
      ? weather.hours.find(
          (h) => h.hour === new Date(selected.slot.start_time).getUTCHours()
        ) || null
      : null;

  return (
    <div className="page-container">
      <div style={{ marginBottom: "0.85rem" }}>
        <button type="button" className="btn btn-secondary" onClick={() => navigate("/")}>
          <ArrowLeft size={18} />
          Tutti i centri
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {feedback && (
        <div
          className="alert alert-success"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "0.75rem",
          }}
        >
          <span>{feedback}</span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => navigate("/bookings")}
          >
            Vedi le mie prenotazioni
          </button>
        </div>
      )}

      {loading && !center ? (
        <div className="card">
          <p style={{ color: "var(--muted)" }}>Caricamento centro...</p>
        </div>
      ) : (
        center && (
          <>
            {/* Intestazione Centro + Indirizzo + Vedi sulla mappa */}
            <div className="card" style={{ marginBottom: "1.1rem" }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: "0.85rem",
                  marginBottom: "1rem",
                }}
              >
                <div>
                  <h1 className="page-title" style={{ marginBottom: "0.35rem" }}>
                    {center.name}
                  </h1>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.45rem",
                      color: "var(--muted)",
                    }}
                  >
                    <MapPin size={17} color="#0077ff" />
                    <span>{center.address}</span>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => navigate(`/map?center=${center.id}`)}
                >
                  <MapIcon size={18} />
                  Vedi sulla mappa
                </button>
              </div>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "0.75rem",
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <div className="pill-row">
                  <button
                    type="button"
                    className={`pill-btn ${targetDate === tomorrowIso ? "active" : ""}`}
                    onClick={() => changeDate(tomorrowIso)}
                  >
                    Domani
                  </button>
                  <button
                    type="button"
                    className={`pill-btn ${targetDate === afterTomorrowIso ? "active" : ""}`}
                    onClick={() => changeDate(afterTomorrowIso)}
                  >
                    Dopodomani
                  </button>
                  <input
                    type="date"
                    required
                    className="form-control"
                    style={{ width: "auto" }}
                    value={targetDate}
                    onChange={(e) => changeDate(e.target.value)}
                  />
                </div>

                {(availableFormats.length > 1 || (hasCovered && hasUncovered)) && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                    {availableFormats.length > 1 && (
                      <div className="pill-row">
                        <button
                          type="button"
                          className={`pill-btn ${formatFilter === "" ? "active" : ""}`}
                          onClick={() => setFormatFilter("")}
                        >
                          Tutti
                        </button>
                        {availableFormats.map((fmt) => (
                          <button
                            key={fmt}
                            type="button"
                            className={`pill-btn ${formatFilter === String(fmt) ? "active" : ""}`}
                            onClick={() => setFormatFilter(String(fmt))}
                          >
                            a {fmt}
                          </button>
                        ))}
                      </div>
                    )}

                    {hasCovered && hasUncovered && (
                      <div className="pill-row">
                        {[
                          { value: "", label: "Tutti" },
                          { value: "true", label: "Coperti" },
                          { value: "false", label: "Scoperti" },
                        ].map((item) => (
                          <button
                            key={item.label}
                            type="button"
                            className={`pill-btn ${coveredFilter === item.value ? "active" : ""}`}
                            onClick={() => setCoveredFilter(item.value)}
                          >
                            {item.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Griglia Orari */}
            <div className="card" style={{ marginBottom: "1.1rem" }}>
              <h2 className="card-title" style={{ marginBottom: "0.85rem" }}>
                Scegli campo e orario
              </h2>
              {visibleAvailability.length === 0 ? (
                <p style={{ color: "var(--muted)" }}>
                  Nessuna configurazione attiva per questo formato.
                </p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
                  {visibleAvailability.map((cfg) => (
                    <div key={cfg.pitch_config_id} className="card-subtle">
                      <div className="card-header" style={{ marginBottom: "0.3rem" }}>
                        <strong>{cfg.label}</strong>
                        <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                          <span className="badge badge-blue">Calcio a {cfg.format}</span>
                          <span className={`badge ${cfg.is_covered ? "badge-green" : "badge-gray"}`}>
                            {cfg.is_covered ? "Coperto" : "Scoperto"}
                          </span>
                          {cfg.requires_approval ? (
                            <span className="badge badge-amber">Su richiesta</span>
                          ) : (
                            <span className="badge badge-green">Immediata</span>
                          )}
                          <span className="badge badge-gray">€{cfg.price_per_hour.toFixed(0)}/h</span>
                        </div>
                      </div>

                      <div className="slot-grid">
                        {cfg.slots.map((slot) => {
                          const hourLabel = formatTimeRome(slot.start_time);
                          const isSelected =
                            selected &&
                            selected.cfg.pitch_config_id === cfg.pitch_config_id &&
                            selected.slot.start_time === slot.start_time;

                          const cssClass = isSelected
                            ? "selected"
                            : slot.status === "AVAILABLE"
                              ? "available"
                              : slot.status === "PENDING_APPROVAL"
                                ? "pending"
                                : "unavailable";

                          return (
                            <button
                              key={slot.start_time}
                              type="button"
                              className={`slot-btn ${cssClass}`}
                              title={slot.reason || "Clicca per selezionare questo orario"}
                              disabled={slot.status !== "AVAILABLE"}
                              onClick={() => handleSelectSlot(cfg, slot)}
                            >
                              <div>{hourLabel}</div>
                              <div style={{ fontSize: "0.74rem", fontWeight: 500 }}>
                                {isSelected
                                  ? "Selezionato"
                                  : slot.status === "AVAILABLE"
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

            {/* Pannello Riepilogo + Meteo dell'ora selezionata + Conferma */}
            {selected && (
              <div ref={confirmRef} className="card" style={{ marginBottom: "1.1rem", borderColor: "var(--primary)" }}>
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Riepilogo Prenotazione</h2>
                    <p style={{ fontSize: "0.9rem", color: "var(--muted)" }}>
                      {selected.cfg.label} · {formatDateTimeRome(selected.slot.start_time)} · €
                      {selected.cfg.price_per_hour.toFixed(2)}/h
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setSelected(null)}
                  >
                    Cambia ora
                  </button>
                </div>

                {/* Meteo specifico per l'ora scelta */}
                <SlotWeatherBox
                  hourWeather={selectedHourWeather}
                  targetDate={targetDate}
                  isCovered={selected.cfg.is_covered}
                />

                {selected.cfg.requires_approval && (
                  <div className="alert alert-amber">
                    <strong>Divisione su richiesta:</strong> il gestore confermerà in base alla
                    disponibilità di porte mobili e reti divisorie.
                  </div>
                )}

                {bookingError && <div className="alert alert-error">{bookingError}</div>}

                <form onSubmit={handleConfirmBooking}>
                  <div className="form-group">
                    <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={openLobby}
                        onChange={(e) => setOpenLobby(e.target.checked)}
                      />
                      <span>Apri annuncio su &ldquo;Manca il Decimo!&rdquo;</span>
                    </label>
                  </div>

                  {openLobby && (
                    <div className="card-subtle grid-2" style={{ marginBottom: "0.85rem", gap: "0.75rem" }}>
                      <div className="form-group" style={{ marginBottom: 0 }}>
                        <label className="form-label">Giocatori mancanti</label>
                        <input
                          type="number"
                          min={1}
                          max={21}
                          required
                          className="form-control"
                          value={missingPlayers}
                          onChange={(e) => setMissingPlayers(e.target.value)}
                        />
                      </div>
                      <div className="form-group" style={{ marginBottom: 0 }}>
                        <label className="form-label">Ruolo prioritario (Observer)</label>
                        <select
                          className="form-control"
                          value={neededPosition}
                          onChange={(e) => setNeededPosition(e.target.value)}
                        >
                          <option value="PORTIERE">Portiere</option>
                          <option value="DIFENSORE">Difensore</option>
                          <option value="CENTROCAMPISTA">Centrocampista</option>
                          <option value="ATTACCANTE">Attaccante</option>
                          <option value="ANY">Qualsiasi ruolo</option>
                        </select>
                      </div>
                      <div className="form-group" style={{ marginBottom: 0 }}>
                        <label className="form-label">Dettagli ruoli</label>
                        <input
                          type="text"
                          className="form-control"
                          value={neededRoles}
                          onChange={(e) => setNeededRoles(e.target.value)}
                        />
                      </div>
                      <div className="form-group" style={{ marginBottom: 0 }}>
                        <label className="form-label">Quota giocatore (€)</label>
                        <input
                          type="number"
                          step="0.5"
                          min="0"
                          className="form-control"
                          value={pricePerPlayer}
                          onChange={(e) => setPricePerPlayer(e.target.value)}
                        />
                      </div>
                    </div>
                  )}

                  <div className="form-group">
                    <label className="form-label">Note (opzionale)</label>
                    <input
                      type="text"
                      className="form-control"
                      placeholder="Es. Livello amatoriale"
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                    />
                  </div>

                  {user ? (
                    <button
                      type="submit"
                      className="btn btn-primary btn-lg"
                      style={{ width: "100%" }}
                      disabled={submitting}
                    >
                      {submitting
                        ? "Invio in corso..."
                        : selected.cfg.requires_approval
                          ? "Invia Richiesta Divisione"
                          : "Conferma Prenotazione"}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-primary btn-lg"
                      style={{ width: "100%" }}
                      onClick={() => navigate("/auth")}
                    >
                      Accedi per Confermare
                    </button>
                  )}
                </form>
              </div>
            )}

            {/* Meteo completo della giornata stile iOS/Android in basso */}
            <WeatherForecastCard
              title={`Previsioni Meteo · ${center.name}`}
              targetDate={targetDate}
              weather={weather}
              selectedHour={selectedHourWeather?.hour ?? null}
              onSelectCoveredAlternative={(alt) =>
                navigate(`/centers/${alt.center_id}?date=${targetDate}`)
              }
            />
          </>
        )
      )}
    </div>
  );
}
