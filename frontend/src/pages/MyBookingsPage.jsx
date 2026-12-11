import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  CalendarCheck,
  CalendarPlus,
  Clock,
  ExternalLink,
  Pencil,
  Trash2,
  Users,
} from "lucide-react";
import { bookingsApi } from "../api/client.js";
import GoogleCalendarButton from "../components/GoogleCalendarButton.jsx";
import MatchShareActions from "../components/MatchShareActions.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";
import { formatDateRangeRome, getRomeDateIso, parseUtcIso } from "../utils/datetime.js";

const STATUS_BADGES = {
  CONFIRMED: { cls: "badge-green", label: "Confermata" },
  PENDING_APPROVAL: { cls: "badge-amber", label: "Attesa Divisione" },
  REJECTED: { cls: "badge-red", label: "Divisione Rifiutata" },
  CANCELLED: { cls: "badge-gray", label: "Annullata" },
  MAINT_BLOCKED: { cls: "badge-red", label: "Bloccata per Guasto" },
};

const POSITION_LABELS = {
  ANY: "Qualsiasi ruolo",
  PORTIERE: "Portiere",
  DIFENSORE: "Difensore",
  CENTROCAMPISTA: "Centrocampista",
  ATTACCANTE: "Attaccante",
};

const SKILL_LEVEL_LABELS = {
  PRINCIPIANTE: "Principiante",
  INTERMEDIO: "Intermedio",
  COMPETITIVO: "Competitivo",
};

function isBookingActive(b, now = new Date()) {
  return (
    (b.status === "CONFIRMED" || b.status === "PENDING_APPROVAL") &&
    parseUtcIso(b.end_time) >= now
  );
}

function formatBookingSlot(startIso, endIso) {
  return formatDateRangeRome(startIso, endIso);
}

export default function MyBookingsPage() {
  const { user } = useAuth();
  const { lastEvent } = useLive();
  const navigate = useNavigate();

  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(Boolean(user));
  const [filter, setFilter] = useState("all");
  const [editingId, setEditingId] = useState(null);
  const [editForm, setEditForm] = useState({
    open_lobby: false,
    missing_players: 1,
    needed_position: "ANY",
    needed_roles: "",
    skill_level: "ANY",
    price_per_player: 5,
    notes: "",
  });
  const [confirmCancelId, setConfirmCancelId] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [message, setMessage] = useState({ type: "", text: "" });

  const loadBookings = useCallback(async () => {
    if (!user) {
      setBookings([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const data = await bookingsApi.listMy();
      setBookings(data);
    } catch (err) {
      setMessage({
        type: "error",
        text: err.message || "Errore nel caricamento delle tue prenotazioni.",
      });
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  useEffect(() => {
    if (!lastEvent || !user) return;
    if (
      lastEvent.type === "SLOT_UPDATED" ||
      lastEvent.type === "LOBBY_UPDATED" ||
      lastEvent.type === "NOTIFICATION"
    ) {
      loadBookings();
    }
  }, [lastEvent, user, loadBookings]);

  const counts = useMemo(() => {
    const now = new Date();
    const active = bookings.filter((b) => isBookingActive(b, now)).length;
    const pending = bookings.filter((b) => b.status === "PENDING_APPROVAL").length;
    const history = bookings.filter((b) => !isBookingActive(b, now)).length;
    return {
      all: bookings.length,
      active,
      pending,
      history,
    };
  }, [bookings]);

  const visibleBookings = useMemo(() => {
    const now = new Date();
    const filtered = bookings.filter((b) => {
      if (filter === "active") return isBookingActive(b, now);
      if (filter === "pending") return b.status === "PENDING_APPROVAL";
      if (filter === "history") return !isBookingActive(b, now);
      return true;
    });

    return [...filtered].sort((a, b) => {
      if (filter === "active" || filter === "pending") {
        return parseUtcIso(a.start_time) - parseUtcIso(b.start_time);
      }
      if (filter === "all") {
        const aActive = isBookingActive(a, now) ? 0 : 1;
        const bActive = isBookingActive(b, now) ? 0 : 1;
        if (aActive !== bActive) return aActive - bActive;
        if (aActive === 0) return parseUtcIso(a.start_time) - parseUtcIso(b.start_time);
      }
      return parseUtcIso(b.start_time) - parseUtcIso(a.start_time);
    });
  }, [bookings, filter]);

  const startEdit = (booking) => {
    setConfirmCancelId(null);
    setEditingId(booking.id);
    setEditForm({
      open_lobby: booking.open_lobby,
      missing_players: booking.missing_players || 1,
      needed_position: booking.needed_position || "ANY",
      needed_roles: booking.needed_roles || "",
      skill_level: booking.skill_level || "ANY",
      price_per_player: booking.price_per_player ?? "",
      notes: booking.notes || "",
    });
  };

  const handleSaveEdit = async (e, bookingId) => {
    e.preventDefault();
    setBusyId(bookingId);
    setMessage({ type: "", text: "" });
    try {
      await bookingsApi.update(bookingId, {
        ...editForm,
        missing_players: editForm.open_lobby ? Number(editForm.missing_players) : 0,
        price_per_player:
          editForm.price_per_player === "" ? null : Number(editForm.price_per_player),
      });
      setEditingId(null);
      setMessage({ type: "success", text: "Prenotazione aggiornata!" });
      loadBookings();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleConfirmCancel = async (bookingId) => {
    setBusyId(bookingId);
    setMessage({ type: "", text: "" });
    try {
      await bookingsApi.cancel(bookingId);
      setConfirmCancelId(null);
      if (editingId === bookingId) setEditingId(null);
      setMessage({ type: "info", text: "Prenotazione annullata e slot liberato." });
      loadBookings();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const handleLeave = async (bookingId) => {
    setBusyId(bookingId);
    setMessage({ type: "", text: "" });
    try {
      await bookingsApi.leaveLobby(bookingId);
      setMessage({
        type: "info",
        text: "Hai lasciato la partita; il posto è tornato disponibile in bacheca.",
      });
      loadBookings();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Le mie prenotazioni</h1>
          <p className="page-subtitle">
            Gestisci le tue partite confermate, richieste in attesa e partecipazioni
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => navigate("/")}
        >
          <CalendarPlus size={18} />
          Prenota un campo
        </button>
      </div>

      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      {!user ? (
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", marginBottom: "0.5rem" }}>
            <CalendarCheck size={20} color="#0077ff" />
            <h2 className="card-title">Accedi per vedere le tue prenotazioni</h2>
          </div>
          <p style={{ color: "var(--muted)", marginBottom: "1rem" }}>
            Effettua l&apos;accesso per consultare le partite prenotate, lo stato delle richieste di
            divisione campo e gli annullamenti.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => navigate("/auth")}
          >
            Vai al Login
          </button>
        </div>
      ) : (
        <>
          <div className="pill-row" style={{ marginBottom: "1.15rem" }}>
            {[
              { id: "all", label: `Tutte (${counts.all})` },
              { id: "active", label: `Attive (${counts.active})` },
              { id: "pending", label: `In attesa (${counts.pending})` },
              { id: "history", label: `Storico (${counts.history})` },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                className={`pill-btn ${filter === item.id ? "active" : ""}`}
                onClick={() => setFilter(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>

          {loading && bookings.length === 0 ? (
            <div className="card">
              <p style={{ color: "var(--muted)" }}>Caricamento prenotazioni...</p>
            </div>
          ) : visibleBookings.length === 0 ? (
            <div className="card">
              <p style={{ color: "var(--muted)", marginBottom: "0.9rem" }}>
                {bookings.length === 0
                  ? "Non hai ancora effettuato nessuna prenotazione o iscrizione."
                  : "Nessuna prenotazione trovata in questa categoria."}
              </p>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => navigate("/")}
              >
                <CalendarPlus size={18} />
                Prenota ora
              </button>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
              {visibleBookings.map((b) => {
                const badge = STATUS_BADGES[b.status] || {
                  cls: "badge-gray",
                  label: b.status,
                };
                const isOrganizer = b.organizer_id === user.id;
                const canModify =
                  isOrganizer &&
                  b.status !== "CANCELLED" &&
                  b.status !== "REJECTED" &&
                  b.status !== "MAINT_BLOCKED";
                const canLeave = !isOrganizer && b.status === "CONFIRMED";
                const isBusy = busyId === b.id;

                return (
                  <div key={b.id} className="card">
                    <div className="card-header" style={{ alignItems: "flex-start" }}>
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
                          <h2 className="card-title">{b.center_name}</h2>
                          <span className="badge badge-blue">Calcio a {b.pitch_format}</span>
                          <span className="badge badge-gray">
                            {isOrganizer ? "Organizzatore" : "Partecipante"}
                          </span>
                        </div>
                        <div style={{ fontSize: "0.95rem", fontWeight: 600, marginTop: "0.25rem" }}>
                          {b.pitch_config_label}
                        </div>
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "0.4rem",
                            fontSize: "0.86rem",
                            color: "var(--muted)",
                            marginTop: "0.25rem",
                          }}
                        >
                          <Clock size={15} color="#0077ff" />
                          <span>{formatBookingSlot(b.start_time, b.end_time)}</span>
                        </div>
                      </div>

                      <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", alignItems: "center" }}>
                        <span className={`badge ${badge.cls}`}>{badge.label}</span>
                        {b.open_lobby && b.status === "CONFIRMED" && (
                          <span className="badge badge-blue">
                            Lobby aperta · {b.missing_players} {b.missing_players === 1 ? "posto" : "posti"}
                          </span>
                        )}
                        {b.skill_level && b.skill_level !== "ANY" && (
                          <span className="badge badge-gray">
                            Livello: {SKILL_LEVEL_LABELS[b.skill_level] || b.skill_level}
                          </span>
                        )}
                      </div>
                    </div>

                    {(b.open_lobby || b.notes || b.participants.length > 0) && (
                      <div
                        className="card-subtle"
                        style={{
                          marginBottom: "0.85rem",
                          display: "flex",
                          flexDirection: "column",
                          gap: "0.35rem",
                          fontSize: "0.86rem",
                        }}
                      >
                        {b.open_lobby && (
                          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
                            <Users size={15} color="#0077ff" />
                            <span>
                              <strong>Ruolo cercato:</strong>{" "}
                              {POSITION_LABELS[b.needed_position] || b.needed_position}
                              {b.needed_roles ? ` (${b.needed_roles})` : ""}
                              {b.price_per_player !== null && b.price_per_player !== undefined
                                ? ` · Quota €${Number(b.price_per_player).toFixed(2)}`
                                : ""}
                            </span>
                          </div>
                        )}
                        {b.participants.length > 0 && (
                          <div style={{ color: "var(--muted)" }}>
                            <strong>Partecipanti iscritti:</strong>{" "}
                            {b.participants
                              .map((p) => `${p.user_name} (${p.chosen_role})`)
                              .join(", ")}
                          </div>
                        )}
                        {b.notes && (
                          <div style={{ color: "var(--muted)" }}>
                            <strong>Note:</strong> {b.notes}
                          </div>
                        )}
                      </div>
                    )}

                    {editingId === b.id ? (
                      <form onSubmit={(e) => handleSaveEdit(e, b.id)} className="card-subtle">
                        <div className="form-group">
                          <label style={{ display: "flex", gap: "0.5rem", alignItems: "center", cursor: "pointer" }}>
                            <input
                              type="checkbox"
                              checked={editForm.open_lobby}
                              onChange={(e) =>
                                setEditForm((f) => ({ ...f, open_lobby: e.target.checked }))
                              }
                            />
                            <span>Mantieni aperta la bacheca &ldquo;Manca il Decimo&rdquo;</span>
                          </label>
                        </div>

                        {editForm.open_lobby && (
                          <div className="grid-2" style={{ gap: "0.75rem" }}>
                            <div className="form-group">
                              <label className="form-label">Giocatori mancanti</label>
                              <input
                                type="number"
                                required
                                min={1}
                                max={21}
                                className="form-control"
                                value={editForm.missing_players}
                                onChange={(e) =>
                                  setEditForm((f) => ({ ...f, missing_players: e.target.value }))
                                }
                              />
                            </div>
                            <div className="form-group">
                              <label className="form-label">Ruolo prioritario (Observer)</label>
                              <select
                                className="form-control"
                                value={editForm.needed_position}
                                onChange={(e) =>
                                  setEditForm((f) => ({ ...f, needed_position: e.target.value }))
                                }
                              >
                                <option value="PORTIERE">Portiere</option>
                                <option value="DIFENSORE">Difensore</option>
                                <option value="CENTROCAMPISTA">Centrocampista</option>
                                <option value="ATTACCANTE">Attaccante</option>
                                <option value="ANY">Qualsiasi ruolo</option>
                              </select>
                            </div>
                            <div className="form-group">
                              <label className="form-label">Dettagli ruoli cercati</label>
                              <input
                                type="text"
                                className="form-control"
                                value={editForm.needed_roles}
                                onChange={(e) =>
                                  setEditForm((f) => ({ ...f, needed_roles: e.target.value }))
                                }
                              />
                            </div>
                            <div className="form-group">
                              <label className="form-label">Quota giocatore (€)</label>
                              <input
                                type="number"
                                step="0.5"
                                min="0"
                                placeholder="Opzionale"
                                className="form-control"
                                value={editForm.price_per_player}
                                onChange={(e) =>
                                  setEditForm((f) => ({ ...f, price_per_player: e.target.value }))
                                }
                              />
                            </div>
                            <div className="form-group">
                              <label className="form-label">Livello consigliato</label>
                              <select
                                className="form-control"
                                value={editForm.skill_level}
                                onChange={(e) =>
                                  setEditForm((f) => ({ ...f, skill_level: e.target.value }))
                                }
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
                          <label className="form-label">Note</label>
                          <input
                            type="text"
                            className="form-control"
                            value={editForm.notes}
                            onChange={(e) =>
                              setEditForm((f) => ({ ...f, notes: e.target.value }))
                            }
                          />
                        </div>

                        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                          <button type="submit" className="btn btn-primary btn-sm" disabled={isBusy}>
                            {isBusy ? "Salvataggio..." : "Salva Modifiche"}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setEditingId(null)}
                            disabled={isBusy}
                          >
                            Chiudi
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", alignItems: "center" }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() =>
                            navigate(`/centers/${b.center_id}?date=${getRomeDateIso(b.start_time)}`)
                          }
                        >
                          <ExternalLink size={15} />
                          Vai al centro
                        </button>

                        {(b.status === "CONFIRMED" || b.status === "PENDING_APPROVAL") && (
                          <>
                            <GoogleCalendarButton
                              title={`Partita Calcio a ${b.pitch_format} · ${b.center_name}`}
                              startTime={b.start_time}
                              endTime={b.end_time}
                              location={
                                b.center_address
                                  ? `${b.center_name}, ${b.center_address}`
                                  : [b.center_name, b.center_city].filter(Boolean).join(", ")
                              }
                              description={`Campo: ${b.pitch_config_label}${b.notes ? `\nNote: ${b.notes}` : ""}\nPrenotato su PitchPulse`}
                              label="Google Calendar"
                            />
                            <MatchShareActions
                              bookingId={b.id}
                              centerId={b.center_id}
                              centerName={b.center_name}
                              centerAddress={b.center_address || ""}
                              pitchLabel={b.pitch_config_label}
                              pitchFormat={b.pitch_format}
                              startTime={b.start_time}
                              endTime={b.end_time}
                              pricePerPlayer={b.price_per_player}
                              openLobby={b.open_lobby}
                              missingPlayers={b.missing_players}
                              neededPosition={b.needed_position}
                              skillLevel={b.skill_level || "ANY"}
                              notes={b.notes || ""}
                              compact={true}
                            />
                          </>
                        )}

                        {canModify && (
                          <>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => startEdit(b)}
                              disabled={isBusy}
                            >
                              <Pencil size={15} />
                              Modifica Bacheca / Note
                            </button>

                            {confirmCancelId === b.id ? (
                              <>
                                <button
                                  type="button"
                                  className="btn btn-danger btn-sm"
                                  onClick={() => handleConfirmCancel(b.id)}
                                  disabled={isBusy}
                                >
                                  {isBusy ? "Annullamento..." : "Conferma annullamento"}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => setConfirmCancelId(null)}
                                  disabled={isBusy}
                                >
                                  Indietro
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                onClick={() => setConfirmCancelId(b.id)}
                                disabled={isBusy}
                              >
                                <Trash2 size={15} />
                                Annulla Prenotazione
                              </button>
                            )}
                          </>
                        )}

                        {canLeave && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => handleLeave(b.id)}
                            disabled={isBusy}
                          >
                            {isBusy ? "Uscita..." : "Esci dalla Partita"}
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
