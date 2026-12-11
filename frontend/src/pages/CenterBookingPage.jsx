import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Bell, BellOff, Map as MapIcon, MapPin } from "lucide-react";
import { bookingsApi, centersApi, weatherApi } from "../api/client.js";
import GoogleCalendarButton from "../components/GoogleCalendarButton.jsx";
import MatchShareActions from "../components/MatchShareActions.jsx";
import { SlotWeatherBox, WeatherForecastCard } from "../components/WeatherWidget.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";
import { formatDateRangeRome, formatTimeRome, parseUtcIso } from "../utils/datetime.js";

const DURATION_OPTIONS = [
  { minutes: 60, label: "1h" },
  { minutes: 90, label: "1h30" },
  { minutes: 120, label: "2h" },
];

function canExtendSlot(cfg, slot) {
  if (!cfg || !slot) return false;
  const endMs = parseUtcIso(slot.end_time).getTime();
  return cfg.slots.some(
    (s) => s.status === "AVAILABLE" && parseUtcIso(s.start_time).getTime() === endMs
  );
}

function getLocalDateIso(offsetDays = 0) {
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

  const todayIso = getLocalDateIso(0);
  const initialDate = searchParams.get("date") || todayIso;

  const [center, setCenter] = useState(null);
  const [targetDate, setTargetDate] = useState(initialDate);
  const [formatFilter, setFormatFilter] = useState("");
  const [coveredFilter, setCoveredFilter] = useState("");
  const [availability, setAvailability] = useState([]);
  const [weather, setWeather] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [lastCreatedBooking, setLastCreatedBooking] = useState(null);

  // Stato prenotazione inline sullo slot selezionato + avvisi slot occupati
  const [selected, setSelected] = useState(null); // { cfg, slot }
  const [watchedSlot, setWatchedSlot] = useState(null); // { cfg, slot }
  const [slotAlerts, setSlotAlerts] = useState([]);
  const [alertBusy, setAlertBusy] = useState(false);
  const [durationMinutes, setDurationMinutes] = useState(60);
  const [openLobby, setOpenLobby] = useState(false);
  const [missingPlayers, setMissingPlayers] = useState(1);
  const [neededPosition, setNeededPosition] = useState("PORTIERE");
  const [neededRoles, setNeededRoles] = useState("1 Portiere");
  const [skillLevel, setSkillLevel] = useState("ANY");
  const [pricePerPlayer, setPricePerPlayer] = useState(5);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [bookingError, setBookingError] = useState("");

  const confirmRef = useRef(null);

  const loadAlerts = useCallback(async () => {
    if (!user || !centerId) {
      setSlotAlerts([]);
      return;
    }
    try {
      const list = await bookingsApi.listAlerts(centerId);
      setSlotAlerts(list || []);
    } catch {
      setSlotAlerts([]);
    }
  }, [user, centerId]);

  const isToday = targetDate === todayIso;

  const loadCenterAndSchedule = useCallback(async () => {
    if (!centerId || !targetDate) return;
    setLoading(true);
    setError("");
    try {
      const [centerData, availData, weatherData] = await Promise.all([
        centersApi.getDetail(centerId),
        bookingsApi.getAvailability(centerId, targetDate),
        weatherApi.getForCenter(centerId, targetDate, { next24h: isToday }).catch(() => null),
      ]);
      setCenter(centerData);
      setAvailability(availData);
      setWeather(weatherData);
    } catch (err) {
      setError(err.message || "Errore nel caricamento del centro sportivo.");
    } finally {
      setLoading(false);
    }
  }, [centerId, targetDate, isToday]);

  useEffect(() => {
    setFormatFilter("");
    setCoveredFilter("");
  }, [centerId]);

  useEffect(() => {
    setSelected(null);
    setWatchedSlot(null);
    loadCenterAndSchedule();
  }, [loadCenterAndSchedule]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === "SLOT_UPDATED" || lastEvent.type === "PITCH_STATUS_CHANGED") {
      loadCenterAndSchedule();
      loadAlerts();
    } else if (lastEvent.type === "NOTIFICATION") {
      loadAlerts();
    }
  }, [lastEvent, loadCenterAndSchedule, loadAlerts]);

  const changeDate = (nextDate) => {
    const clean = nextDate || todayIso;
    setTargetDate(clean);
    setSearchParams({ date: clean }, { replace: true });
  };

  const canExtendSelected = selected ? canExtendSlot(selected.cfg, selected.slot) : false;
  const effectiveDurationMinutes = canExtendSelected ? durationMinutes : 60;
  const selectedEndIso = selected
    ? new Date(
        parseUtcIso(selected.slot.start_time).getTime() + effectiveDurationMinutes * 60_000
      ).toISOString()
    : null;
  const totalPitchPrice = selected
    ? Number((selected.cfg.price_per_hour * (effectiveDurationMinutes / 60)).toFixed(2))
    : 0;

  const handleSelectSlot = (cfg, slot) => {
    if (slot.status !== "AVAILABLE") return;
    if (parseUtcIso(slot.end_time).getTime() <= Date.now()) return;
    setWatchedSlot(null);
    setSelected({ cfg, slot });
    setDurationMinutes(60);
    setSkillLevel(user?.skill_level || "ANY");
    setBookingError("");
    setFeedback("");
    setLastCreatedBooking(null);
    setPricePerPlayer(Number((cfg.price_per_hour / (cfg.format * 2)).toFixed(1)));
    setTimeout(() => {
      confirmRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 50);
  };

  const handleSelectOccupiedSlot = (cfg, slot) => {
    if (slot.status !== "UNAVAILABLE") return;
    if (parseUtcIso(slot.end_time).getTime() <= Date.now()) return;
    setSelected(null);
    setWatchedSlot({ cfg, slot });
    setBookingError("");
    setFeedback("");
    setTimeout(() => {
      confirmRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 50);
  };

  const findSlotAlert = (cfg, slot) => {
    if (!cfg || !slot) return null;
    const slotMs = parseUtcIso(slot.start_time).getTime();
    return (
      slotAlerts.find(
        (a) =>
          a.pitch_config_id === cfg.pitch_config_id &&
          parseUtcIso(a.start_time).getTime() === slotMs
      ) || null
    );
  };

  const handleEnableAlert = async () => {
    if (!watchedSlot) return;
    if (!user) {
      navigate("/auth");
      return;
    }
    setAlertBusy(true);
    setError("");
    try {
      await bookingsApi.createAlert({
        pitch_config_id: watchedSlot.cfg.pitch_config_id,
        start_time: watchedSlot.slot.start_time,
        end_time: watchedSlot.slot.end_time,
      });
      await loadAlerts();
      setFeedback(
        `Avviso attivo per ${watchedSlot.cfg.label} (${formatTimeRome(watchedSlot.slot.start_time)}): ti avviseremo appena si libera!`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setAlertBusy(false);
    }
  };

  const handleDisableAlert = async (alertId) => {
    setAlertBusy(true);
    setError("");
    try {
      await bookingsApi.deleteAlert(alertId);
      await loadAlerts();
      setFeedback("Avviso sullo slot disattivato.");
    } catch (err) {
      setError(err.message);
    } finally {
      setAlertBusy(false);
    }
  };

  const handleDurationChange = (nextMinutes) => {
    if (!selected) return;
    setDurationMinutes(nextMinutes);
    const nextTotal = selected.cfg.price_per_hour * (nextMinutes / 60);
    setPricePerPlayer(Number((nextTotal / (selected.cfg.format * 2)).toFixed(1)));
  };

  const handleConfirmBooking = async (e) => {
    e.preventDefault();
    if (!user) {
      navigate("/auth");
      return;
    }
    if (!selected || !selectedEndIso) return;

    setSubmitting(true);
    setBookingError("");
    try {
      const created = await bookingsApi.create({
        pitch_config_id: selected.cfg.pitch_config_id,
        start_time: selected.slot.start_time,
        end_time: selectedEndIso,
        open_lobby: openLobby,
        missing_players: openLobby ? Number(missingPlayers) : 0,
        needed_position: openLobby ? neededPosition : "ANY",
        needed_roles: openLobby ? neededRoles : null,
        skill_level: openLobby ? skillLevel : "ANY",
        price_per_player: openLobby ? Number(pricePerPlayer) : null,
        notes: notes || null,
      });
      const startFinal = created.start_time || selected.slot.start_time;
      const endFinal = created.end_time || selectedEndIso;
      const computedPerPlayer = Number(
        (totalPitchPrice / (selected.cfg.format * 2)).toFixed(2)
      );
      setLastCreatedBooking({
        bookingId: created.id,
        centerId: center.id,
        centerName: center.name,
        centerAddress: center.address,
        pitchLabel: created.pitch_config_label || selected.cfg.label,
        pitchFormat: selected.cfg.format,
        title: `Partita Calcio a ${selected.cfg.format} · ${center.name}`,
        startTime: startFinal,
        endTime: endFinal,
        location: `${center.name}, ${center.address}`,
        description: `Campo: ${created.pitch_config_label || selected.cfg.label}${notes ? `\nNote: ${notes}` : ""}\nPrenotato su PitchPulse`,
        totalPrice: totalPitchPrice,
        pricePerPlayer: openLobby ? Number(pricePerPlayer) : computedPerPlayer,
        openLobby: created.open_lobby,
        missingPlayers: created.missing_players,
        neededPosition: created.needed_position,
        skillLevel: created.skill_level || "ANY",
        notes: created.notes || "",
      });
      setSelected(null);
      setDurationMinutes(60);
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
          (h) =>
            h.time_iso &&
            parseUtcIso(h.time_iso).getTime() === parseUtcIso(selected.slot.start_time).getTime()
        ) ||
        (!isToday
          ? weather.hours.find(
              (h) => h.hour === parseUtcIso(selected.slot.start_time).getUTCHours()
            ) || null
          : null)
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
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
            {lastCreatedBooking && (
              <>
                <GoogleCalendarButton
                  title={lastCreatedBooking.title}
                  startTime={lastCreatedBooking.startTime}
                  endTime={lastCreatedBooking.endTime}
                  location={lastCreatedBooking.location}
                  description={lastCreatedBooking.description}
                />
                <MatchShareActions
                  bookingId={lastCreatedBooking.bookingId}
                  centerId={lastCreatedBooking.centerId}
                  centerName={lastCreatedBooking.centerName}
                  centerAddress={lastCreatedBooking.centerAddress}
                  pitchLabel={lastCreatedBooking.pitchLabel}
                  pitchFormat={lastCreatedBooking.pitchFormat}
                  startTime={lastCreatedBooking.startTime}
                  endTime={lastCreatedBooking.endTime}
                  pricePerPlayer={lastCreatedBooking.pricePerPlayer}
                  totalPrice={lastCreatedBooking.totalPrice}
                  openLobby={lastCreatedBooking.openLobby}
                  missingPlayers={lastCreatedBooking.missingPlayers}
                  neededPosition={lastCreatedBooking.neededPosition}
                  skillLevel={lastCreatedBooking.skillLevel}
                  notes={lastCreatedBooking.notes}
                />
              </>
            )}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => navigate("/bookings")}
            >
              Vedi le mie prenotazioni
            </button>
          </div>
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
                  <input
                    type="date"
                    required
                    aria-label="Data prenotazione"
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
                          const isPast = parseUtcIso(slot.end_time).getTime() <= Date.now();
                          const isSelected =
                            selected &&
                            selected.cfg.pitch_config_id === cfg.pitch_config_id &&
                            selected.slot.start_time === slot.start_time;
                          const isCoveredBySpan =
                            Boolean(selected) &&
                            effectiveDurationMinutes > 60 &&
                            selected.cfg.pitch_config_id === cfg.pitch_config_id &&
                            parseUtcIso(slot.start_time).getTime() ===
                              parseUtcIso(selected.slot.end_time).getTime();
                          const activeAlert =
                            slot.status === "UNAVAILABLE" ? findSlotAlert(cfg, slot) : null;

                          const cssClass = isPast
                            ? "past"
                            : isSelected
                              ? "selected"
                              : isCoveredBySpan
                                ? "selected-span"
                                : slot.status === "AVAILABLE"
                                  ? "available"
                                  : slot.status === "PENDING_APPROVAL"
                                    ? "pending"
                                    : activeAlert
                                      ? "watched"
                                      : "unavailable";

                          const handleSlotClick = () => {
                            if (isPast) return;
                            if (slot.status === "AVAILABLE") {
                              handleSelectSlot(cfg, slot);
                            } else if (slot.status === "UNAVAILABLE") {
                              handleSelectOccupiedSlot(cfg, slot);
                            }
                          };

                          return (
                            <button
                              key={slot.start_time}
                              type="button"
                              className={`slot-btn ${cssClass}`}
                              title={
                                isPast
                                  ? "Orario già trascorso"
                                  : slot.status === "UNAVAILABLE"
                                    ? `${slot.reason || "Slot occupato"} — Clicca per attivare "Avvisami se si libera"`
                                    : slot.reason || "Clicca per selezionare questo orario"
                              }
                              disabled={isPast || slot.status === "PENDING_APPROVAL"}
                              onClick={handleSlotClick}
                            >
                              <div>{hourLabel}</div>
                              <div
                                style={{
                                  fontSize: "0.74rem",
                                  fontWeight: 500,
                                  display: "inline-flex",
                                  alignItems: "center",
                                  justifyContent: "center",
                                  gap: "0.2rem",
                                }}
                              >
                                {isPast
                                  ? "Passato"
                                  : isSelected
                                    ? "Selezionato"
                                    : isCoveredBySpan
                                      ? effectiveDurationMinutes === 90
                                        ? "+30 min"
                                        : "+1h"
                                      : slot.status === "AVAILABLE"
                                        ? "Libero"
                                        : slot.status === "PENDING_APPROVAL"
                                          ? "In attesa"
                                          : activeAlert
                                            ? (
                                              <>
                                                <Bell size={11} aria-hidden="true" />
                                                Avviso
                                              </>
                                            )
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
                      {selected.cfg.label} · {formatDateRangeRome(selected.slot.start_time, selectedEndIso)} · €
                      {totalPitchPrice.toFixed(2)} (€{selected.cfg.price_per_hour.toFixed(2)}/h)
                    </p>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                    <GoogleCalendarButton
                      title={`Partita Calcio a ${selected.cfg.format} · ${center.name}`}
                      startTime={selected.slot.start_time}
                      endTime={selectedEndIso}
                      location={`${center.name}, ${center.address}`}
                      description={`Campo: ${selected.cfg.label}${notes ? `\nNote: ${notes}` : ""}\nPrenotato su PitchPulse`}
                    />
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setSelected(null)}
                    >
                      Cambia ora
                    </button>
                  </div>
                </div>

                {/* Scelta durata partita (1h / 1h30 / 2h) */}
                <div className="form-group" style={{ marginBottom: "0.85rem" }}>
                  <label className="form-label">Durata partita</label>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.65rem", flexWrap: "wrap" }}>
                    <div className="pill-row">
                      {DURATION_OPTIONS.map((opt) => {
                        const disabled = opt.minutes > 60 && !canExtendSelected;
                        return (
                          <button
                            key={opt.minutes}
                            type="button"
                            className={`pill-btn ${effectiveDurationMinutes === opt.minutes ? "active" : ""}`}
                            disabled={disabled}
                            onClick={() => handleDurationChange(opt.minutes)}
                          >
                            {opt.label}
                          </button>
                        );
                      })}
                    </div>
                    {!canExtendSelected && (
                      <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
                        Lo slot successivo non è disponibile (durata massima 1h).
                      </span>
                    )}
                  </div>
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
                      <div className="form-group" style={{ marginBottom: 0 }}>
                        <label className="form-label">Livello consigliato</label>
                        <select
                          className="form-control"
                          value={skillLevel}
                          onChange={(e) => setSkillLevel(e.target.value)}
                        >
                          <option value="ANY">Tutti i livelli</option>
                          <option value="PRINCIPIANTE">Principiante</option>
                          <option value="INTERMEDIO">Intermedio</option>
                          <option value="COMPETITIVO">Competitivo</option>
                        </select>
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

            {/* Pannello "Avvisami se si libera" per slot occupati */}
            {watchedSlot && (() => {
              const activeAlert = findSlotAlert(watchedSlot.cfg, watchedSlot.slot);
              return (
                <div
                  ref={confirmRef}
                  className="card"
                  style={{ marginBottom: "1.1rem", borderColor: "#fb923c" }}
                >
                  <div className="card-header" style={{ marginBottom: "0.4rem" }}>
                    <div>
                      <h2 className="card-title" style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                        <Bell size={18} color="#ea580c" />
                        Avvisami se si libera
                      </h2>
                      <p style={{ fontSize: "0.9rem", color: "var(--muted)" }}>
                        {watchedSlot.cfg.label} ·{" "}
                        {formatDateRangeRome(watchedSlot.slot.start_time, watchedSlot.slot.end_time)}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setWatchedSlot(null)}
                    >
                      Chiudi
                    </button>
                  </div>

                  <p style={{ fontSize: "0.88rem", color: "var(--muted)", marginBottom: "0.9rem" }}>
                    {watchedSlot.slot.reason || "Questo orario è attualmente occupato."} Attiva un
                    avviso per ricevere una notifica in tempo reale (WebSocket / Telegram) se un
                    giocatore annulla la prenotazione.
                  </p>

                  {user ? (
                    activeAlert ? (
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        disabled={alertBusy}
                        onClick={() => handleDisableAlert(activeAlert.id)}
                      >
                        <BellOff size={15} />
                        {alertBusy ? "Disattivazione..." : "Disattiva avviso"}
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={alertBusy}
                        onClick={handleEnableAlert}
                      >
                        <Bell size={15} />
                        {alertBusy ? "Attivazione..." : "Attiva avviso"}
                      </button>
                    )
                  ) : (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => navigate("/auth")}
                    >
                      Accedi per attivare l&apos;avviso
                    </button>
                  )}
                </div>
              );
            })()}

            {/* Meteo completo stile iOS/Android in basso */}
            <WeatherForecastCard
              title={`Previsioni Meteo · ${center.name}`}
              targetDate={targetDate}
              weather={weather}
              rolling24h={isToday}
              selectedHour={selectedHourWeather?.hour ?? null}
              selectedTimeIso={selectedHourWeather?.time_iso ?? null}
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
