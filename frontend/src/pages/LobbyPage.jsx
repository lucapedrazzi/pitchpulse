import { useCallback, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ClipboardList } from "lucide-react";
import { authApi, bookingsApi, centersApi } from "../api/client.js";
import MatchShareActions from "../components/MatchShareActions.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";
import { formatDateRangeRome } from "../utils/datetime.js";

const POSITION_BADGES = {
  ANY: "Qualsiasi ruolo",
  PORTIERE: "Portiere",
  DIFENSORE: "Difensore",
  CENTROCAMPISTA: "Centrocampista",
  ATTACCANTE: "Attaccante",
};

const SKILL_LEVEL_BADGES = {
  PRINCIPIANTE: "Principiante",
  INTERMEDIO: "Intermedio",
  COMPETITIVO: "Competitivo",
};

export default function LobbyPage() {
  const { user, refreshUser } = useAuth();
  const { lastEvent } = useLive();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const highlightedMatchId = Number(searchParams.get("match")) || null;

  const [matches, setMatches] = useState([]);
  const [centers, setCenters] = useState([]);
  const [formatFilter, setFormatFilter] = useState("");
  const [centerFilter, setCenterFilter] = useState("");
  const [positionFilter, setPositionFilter] = useState("");
  const [skillFilter, setSkillFilter] = useState("");
  const [roleInputs, setRoleInputs] = useState({});
  const [prefPos, setPrefPos] = useState("JOLLY");
  const [prefCity, setPrefCity] = useState("Modena");
  const [prefNotify, setPrefNotify] = useState(true);
  const [savingPref, setSavingPref] = useState(false);
  const [message, setMessage] = useState({ type: "", text: "" });

  useEffect(() => {
    if (user) {
      setPrefPos(user.preferred_position || "JOLLY");
      setPrefCity(user.city || "Modena");
      setPrefNotify(Boolean(user.notify_open_matches));
    }
  }, [user]);

  const loadData = useCallback(async () => {
    try {
      const [lobbyData, centerData] = await Promise.all([
        bookingsApi.listLobby({
          format: formatFilter,
          center_id: centerFilter,
          needed_position: positionFilter,
          skill_level: skillFilter,
        }),
        centersApi.listApproved(),
      ]);
      setMatches(lobbyData);
      setCenters(centerData);
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    }
  }, [formatFilter, centerFilter, positionFilter, skillFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!lastEvent) return;
    if (lastEvent.type === "LOBBY_UPDATED" || lastEvent.type === "SLOT_UPDATED") {
      loadData();
    }
  }, [lastEvent, loadData]);

  useEffect(() => {
    if (!highlightedMatchId || matches.length === 0) return;
    const el = document.getElementById(`lobby-match-${highlightedMatchId}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightedMatchId, matches]);

  const handleJoin = async (bookingId) => {
    if (!user) {
      navigate("/auth");
      return;
    }
    const rawRole = (roleInputs[bookingId] || "").trim();
    if (rawRole.length === 1) {
      setMessage({
        type: "error",
        text: "Inserisci un ruolo di almeno 2 caratteri (oppure lascia vuoto per 'Movimento').",
      });
      return;
    }
    const chosenRole = rawRole || "Movimento";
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

  const handleSavePreferences = async (e) => {
    e.preventDefault();
    setSavingPref(true);
    setMessage({ type: "", text: "" });
    try {
      await authApi.updatePreferences({
        preferred_position: prefPos,
        city: prefCity,
        notify_open_matches: prefNotify,
      });
      await refreshUser();
      setMessage({
        type: "success",
        text: "Preferenze ruolo e notifiche Observer aggiornate!",
      });
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setSavingPref(false);
    }
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Bacheca &ldquo;Manca il Decimo!&rdquo;</h1>
          <p className="page-subtitle">
            Unisciti alle partite aperte a Modena o configura le notifiche per ruolo.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => navigate("/bookings")}
        >
          <ClipboardList size={18} />
          Le mie prenotazioni
        </button>
      </div>

      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      {user && (
        <form onSubmit={handleSavePreferences} className="card filters-bar">
          <div className="form-group" style={{ marginBottom: 0, minWidth: "190px" }}>
            <label className="form-label">Il tuo Ruolo Preferito</label>
            <select
              className="form-control"
              value={prefPos}
              onChange={(e) => setPrefPos(e.target.value)}
            >
              <option value="PORTIERE">Portiere</option>
              <option value="DIFENSORE">Difensore</option>
              <option value="CENTROCAMPISTA">Centrocampista</option>
              <option value="ATTACCANTE">Attaccante</option>
              <option value="JOLLY">Jolly (Tutti i ruoli)</option>
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0, minWidth: "150px" }}>
            <label className="form-label">Città notifiche</label>
            <input
              type="text"
              required
              minLength={2}
              className="form-control"
              value={prefCity}
              onChange={(e) => setPrefCity(e.target.value)}
            />
          </div>
          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.45rem",
              fontSize: "0.86rem",
              cursor: "pointer",
              paddingBottom: "0.45rem",
            }}
          >
            <input
              type="checkbox"
              checked={prefNotify}
              onChange={(e) => setPrefNotify(e.target.checked)}
            />
            <span>Ricevi notifiche quando manca il mio ruolo</span>
          </label>
          <button type="submit" className="btn btn-secondary btn-sm" disabled={savingPref}>
            {savingPref ? "Salvataggio..." : "Salva Preferenze"}
          </button>
        </form>
      )}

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
        <div className="form-group" style={{ marginBottom: 0, minWidth: "170px" }}>
          <label className="form-label">Ruolo cercato</label>
          <select
            className="form-control"
            value={positionFilter}
            onChange={(e) => setPositionFilter(e.target.value)}
          >
            <option value="">Tutti i ruoli</option>
            <option value="PORTIERE">Portiere</option>
            <option value="DIFENSORE">Difensore</option>
            <option value="CENTROCAMPISTA">Centrocampista</option>
            <option value="ATTACCANTE">Attaccante</option>
          </select>
        </div>
        <div className="form-group" style={{ marginBottom: 0, minWidth: "165px" }}>
          <label className="form-label">Livello</label>
          <select
            className="form-control"
            value={skillFilter}
            onChange={(e) => setSkillFilter(e.target.value)}
          >
            <option value="">Tutti i livelli</option>
            <option value="PRINCIPIANTE">Principiante</option>
            <option value="INTERMEDIO">Intermedio</option>
            <option value="COMPETITIVO">Competitivo</option>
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
            const isHighlighted = highlightedMatchId === m.id;

            return (
              <div
                key={m.id}
                id={`lobby-match-${m.id}`}
                className={`card ${isHighlighted ? "lobby-card-highlighted" : ""}`}
                style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}
              >
                <div className="card-header" style={{ marginBottom: 0 }}>
                  <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                    <span className="badge badge-blue">Calcio a {m.pitch_format}</span>
                    <span className="badge badge-green">
                      Cerca: {POSITION_BADGES[m.needed_position] || m.needed_position}
                    </span>
                    {m.skill_level && m.skill_level !== "ANY" && (
                      <span className="badge badge-gray">
                        Livello: {SKILL_LEVEL_BADGES[m.skill_level] || m.skill_level}
                      </span>
                    )}
                    {isHighlighted && <span className="badge badge-blue">Partita condivisa</span>}
                  </div>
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
                    <strong>Quando:</strong> {formatDateRangeRome(m.start_time, m.end_time)}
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

                <div
                  style={{
                    marginTop: "auto",
                    paddingTop: "0.4rem",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.55rem",
                  }}
                >
                  {isOrganizer ? (
                    <div>
                      <span className="badge badge-green">Sei l&apos;organizzatore</span>
                    </div>
                  ) : alreadyJoined ? (
                    <div>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleLeave(m.id)}
                      >
                        Lascia partita
                      </button>
                    </div>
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

                  <MatchShareActions
                    bookingId={m.id}
                    centerId={m.center_id}
                    centerName={m.center_name}
                    centerAddress={m.center_address || ""}
                    pitchLabel={m.pitch_config_label}
                    pitchFormat={m.pitch_format}
                    startTime={m.start_time}
                    endTime={m.end_time}
                    pricePerPlayer={m.price_per_player}
                    openLobby={true}
                    missingPlayers={m.missing_players}
                    neededPosition={m.needed_position}
                    skillLevel={m.skill_level || "ANY"}
                    notes={m.notes || ""}
                    compact={true}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
