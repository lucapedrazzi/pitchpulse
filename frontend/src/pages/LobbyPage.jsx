import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { bookingsApi, centersApi } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";

const STATUS_BADGES = {
  CONFIRMED: { cls: "badge-green", label: "Confermata" },
  PENDING_APPROVAL: { cls: "badge-amber", label: "Attesa Divisione" },
  REJECTED: { cls: "badge-red", label: "Divisione Rifiutata" },
  CANCELLED: { cls: "badge-gray", label: "Annullata" },
  MAINT_BLOCKED: { cls: "badge-red", label: "Bloccata per Guasto" },
};

export default function LobbyPage() {
  const { user } = useAuth();
  const { lastEvent } = useLive();
  const navigate = useNavigate();

  const [tab, setTab] = useState("lobby");
  const [matches, setMatches] = useState([]);
  const [myBookings, setMyBookings] = useState([]);
  const [centers, setCenters] = useState([]);
  const [formatFilter, setFormatFilter] = useState("");
  const [centerFilter, setCenterFilter] = useState("");
  const [roleInputs, setRoleInputs] = useState({});
  const [editingId, setEditingId] = useState(null);
  const [editForm, setEditForm] = useState({
    open_lobby: false,
    missing_players: 1,
    needed_roles: "",
    price_per_player: 5,
    notes: "",
  });
  const [message, setMessage] = useState({ type: "", text: "" });

  const loadData = useCallback(async () => {
    try {
      const [lobbyData, centerData] = await Promise.all([
        bookingsApi.listLobby({ format: formatFilter, center_id: centerFilter }),
        centersApi.listApproved(),
      ]);
      setMatches(lobbyData);
      setCenters(centerData);

      if (user) {
        const myData = await bookingsApi.listMy();
        setMyBookings(myData);
      } else {
        setMyBookings([]);
      }
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    }
  }, [formatFilter, centerFilter, user]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === "LOBBY_UPDATED" || lastEvent.type === "SLOT_UPDATED") {
      loadData();
    }
  }, [lastEvent, loadData]);

  const handleJoin = async (bookingId) => {
    if (!user) {
      navigate("/auth");
      return;
    }
    const chosenRole = roleInputs[bookingId] || "Movimento";
    setMessage({ type: "", text: "" });
    try {
      await bookingsApi.joinLobby(bookingId, chosenRole);
      setMessage({ type: "success", text: `Ti sei unito alla partita come ${chosenRole}!` });
      loadData();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    }
  };

  const handleLeave = async (bookingId) => {
    setMessage({ type: "", text: "" });
    try {
      await bookingsApi.leaveLobby(bookingId);
      setMessage({ type: "info", text: "Hai lasciato la partita; il posto è tornato disponibile." });
      loadData();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    }
  };

  const startEdit = (booking) => {
    setEditingId(booking.id);
    setEditForm({
      open_lobby: booking.open_lobby,
      missing_players: booking.missing_players || 1,
      needed_roles: booking.needed_roles || "",
      price_per_player: booking.price_per_player ?? 5,
      notes: booking.notes || "",
    });
  };

  const handleSaveEdit = async (e, bookingId) => {
    e.preventDefault();
    try {
      await bookingsApi.update(bookingId, {
        ...editForm,
        missing_players: editForm.open_lobby ? Number(editForm.missing_players) : 0,
        price_per_player: Number(editForm.price_per_player),
      });
      setEditingId(null);
      setMessage({ type: "success", text: "Prenotazione aggiornata!" });
      loadData();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    }
  };

  const handleCancel = async (bookingId) => {
    try {
      await bookingsApi.cancel(bookingId);
      setMessage({ type: "info", text: "Prenotazione annullata e slot liberato." });
      loadData();
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    }
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Bacheca &ldquo;Manca il Decimo!&rdquo;</h1>
          <p className="page-subtitle">
            Unisciti alle partite aperte a Modena o gestisci i posti mancanti delle tue prenotazioni.
          </p>
        </div>
      </div>

      <div className="tabs">
        <button
          type="button"
          className={`tab-btn ${tab === "lobby" ? "active" : ""}`}
          onClick={() => setTab("lobby")}
        >
          Bacheca Cittadina ({matches.length})
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "my" ? "active" : ""}`}
          onClick={() => setTab("my")}
        >
          Le Mie Prenotazioni ({myBookings.length})
        </button>
      </div>

      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      {tab === "lobby" && (
        <>
          <div className="card filters-bar">
            <div className="form-group" style={{ marginBottom: 0, minWidth: "150px" }}>
              <label className="form-label">Formato</label>
              <select
                className="form-control"
                value={formatFilter}
                onChange={(e) => setFormatFilter(e.target.value)}
              >
                <option value="">Tutti</option>
                <option value="5">Calcio a 5</option>
                <option value="7">Calcio a 7</option>
                <option value="9">Calcio a 9</option>
                <option value="11">Calcio a 11</option>
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0, minWidth: "220px" }}>
              <label className="form-label">Centro Sportivo</label>
              <select
                className="form-control"
                value={centerFilter}
                onChange={(e) => setCenterFilter(e.target.value)}
              >
                <option value="">Tutti i centri</option>
                {centers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {matches.length === 0 ? (
            <div className="card">
              <p style={{ color: "var(--muted)" }}>
                Al momento non ci sono partite in cerca di giocatori. Prenota un campo e apri la bacheca!
              </p>
            </div>
          ) : (
            <div className="grid-auto">
              {matches.map((m) => {
                const isOrganizer = user && m.organizer_id === user.id;
                const alreadyJoined =
                  user && m.participants.some((p) => p.user_id === user.id);

                return (
                  <div key={m.id} className="card" style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
                    <div className="card-header" style={{ marginBottom: 0 }}>
                      <span className="badge badge-blue">Calcio a {m.pitch_format}</span>
                      <span className="badge badge-amber">
                        Mancano {m.missing_players} giocatori
                      </span>
                    </div>

                    <div>
                      <h3 className="card-title">{m.center_name}</h3>
                      <div style={{ fontSize: "0.86rem", color: "var(--muted)" }}>
                        {m.pitch_config_label}
                      </div>
                    </div>

                    <div className="card-subtle" style={{ fontSize: "0.85rem" }}>
                      <div>
                        <strong>Quando (UTC):</strong>{" "}
                        {new Date(m.start_time).toLocaleString("it-IT", {
                          day: "2-digit",
                          month: "2-digit",
                          hour: "2-digit",
                          minute: "2-digit",
                          timeZone: "UTC",
                        })}
                      </div>
                      <div>
                        <strong>Organizzatore:</strong> {m.organizer_name}
                      </div>
                      {m.needed_roles && (
                        <div>
                          <strong>Ruoli cercati:</strong> {m.needed_roles}
                        </div>
                      )}
                      {m.price_per_player !== null && (
                        <div>
                          <strong>Quota stimata:</strong> €{m.price_per_player.toFixed(2)}
                        </div>
                      )}
                    </div>

                    {m.notes && (
                      <p style={{ fontSize: "0.84rem", color: "var(--muted)" }}>{m.notes}</p>
                    )}

                    {m.participants.length > 0 && (
                      <div style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
                        <strong>Iscritti:</strong>{" "}
                        {m.participants
                          .map((p) => `${p.user_name} (${p.chosen_role})`)
                          .join(", ")}
                      </div>
                    )}

                    <div style={{ marginTop: "auto", paddingTop: "0.4rem" }}>
                      {isOrganizer ? (
                        <span className="badge badge-green">Sei l&apos;organizzatore</span>
                      ) : alreadyJoined ? (
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => handleLeave(m.id)}
                        >
                          Lascia partita
                        </button>
                      ) : (
                        <div style={{ display: "flex", gap: "0.5rem" }}>
                          <input
                            type="text"
                            className="form-control"
                            placeholder="Tuo ruolo (es. Portiere)"
                            value={roleInputs[m.id] || ""}
                            onChange={(e) =>
                              setRoleInputs((prev) => ({ ...prev, [m.id]: e.target.value }))
                            }
                          />
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            style={{ whiteSpace: "nowrap" }}
                            onClick={() => handleJoin(m.id)}
                          >
                            Mi unisco!
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}

      {tab === "my" && (
        <>
          {!user ? (
            <div className="card">
              <p style={{ marginBottom: "0.75rem" }}>
                Effettua l&apos;accesso per visualizzare e gestire le tue prenotazioni.
              </p>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => navigate("/auth")}
              >
                Vai al Login
              </button>
            </div>
          ) : myBookings.length === 0 ? (
            <div className="card">
              <p style={{ color: "var(--muted)" }}>Non hai ancora prenotazioni o partecipazioni.</p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.9rem" }}>
              {myBookings.map((b) => {
                const badge = STATUS_BADGES[b.status] || {
                  cls: "badge-gray",
                  label: b.status,
                };
                const isOrganizer = b.organizer_id === user.id;
                const canModify =
                  isOrganizer &&
                  b.status !== "CANCELLED" &&
                  b.status !== "REJECTED";

                return (
                  <div key={b.id} className="card">
                    <div className="card-header">
                      <div>
                        <h3 className="card-title">
                          {b.center_name} — {b.pitch_config_label}
                        </h3>
                        <div style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
                          {new Date(b.start_time).toLocaleString("it-IT", {
                            day: "2-digit",
                            month: "2-digit",
                            year: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                            timeZone: "UTC",
                          })}{" "}
                          UTC
                        </div>
                      </div>
                      <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                        <span className={`badge ${badge.cls}`}>{badge.label}</span>
                        {b.open_lobby && (
                          <span className="badge badge-blue">
                            Lobby aperta ({b.missing_players} posti)
                          </span>
                        )}
                      </div>
                    </div>

                    {editingId === b.id ? (
                      <form onSubmit={(e) => handleSaveEdit(e, b.id)} className="card-subtle">
                        <div className="form-group">
                          <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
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
                              <label className="form-label">Ruoli cercati</label>
                              <input
                                type="text"
                                className="form-control"
                                value={editForm.needed_roles}
                                onChange={(e) =>
                                  setEditForm((f) => ({ ...f, needed_roles: e.target.value }))
                                }
                              />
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
                        <div style={{ display: "flex", gap: "0.5rem" }}>
                          <button type="submit" className="btn btn-primary btn-sm">
                            Salva Modifiche
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setEditingId(null)}
                          >
                            Annulla
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                        {canModify && (
                          <>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => startEdit(b)}
                            >
                              Modifica Bacheca / Note
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() => handleCancel(b.id)}
                            >
                              Annulla Prenotazione
                            </button>
                          </>
                        )}
                        {!isOrganizer && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => handleLeave(b.id)}
                          >
                            Esci dalla Partita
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
