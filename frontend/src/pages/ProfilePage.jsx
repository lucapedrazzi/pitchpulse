import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Award, Calendar, Clock, LogOut, MapPin, Save, User } from "lucide-react";
import { authApi } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";

const ROLE_LABELS = {
  PLAYER: "Giocatore",
  CENTER_MANAGER: "Gestore Centro",
  PLATFORM_ADMIN: "Admin Rete",
};

const SKILL_LEVEL_OPTIONS = [
  { value: "PRINCIPIANTE", label: "Principiante" },
  { value: "INTERMEDIO", label: "Intermedio" },
  { value: "COMPETITIVO", label: "Competitivo" },
];

const POSITION_OPTIONS = [
  { value: "PORTIERE", label: "Portiere" },
  { value: "DIFENSORE", label: "Difensore" },
  { value: "CENTROCAMPISTA", label: "Centrocampista" },
  { value: "ATTACCANTE", label: "Attaccante" },
  { value: "JOLLY", label: "Jolly (Tutti)" },
];

const PLAY_TIME_OPTIONS = [
  "Mattina (10:00–13:00)",
  "Pomeriggio (14:00–18:00)",
  "Sera (19:00–23:00)",
  "Qualsiasi orario",
];

const PLAY_DAY_OPTIONS = [
  "Settimana",
  "Weekend",
];

function getInitials(name = "") {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export default function ProfilePage() {
  const { user, refreshUser, logout } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [age, setAge] = useState("");
  const [preferredPosition, setPreferredPosition] = useState("JOLLY");
  const [city, setCity] = useState("Modena");
  const [preferredPlayTime, setPreferredPlayTime] = useState("");
  const [preferredPlayDays, setPreferredPlayDays] = useState("");
  const [skillLevel, setSkillLevel] = useState("");
  const [stats, setStats] = useState(null);
  const [notifyOpenMatches, setNotifyOpenMatches] = useState(true);
  const [telegramChatId, setTelegramChatId] = useState("");
  const [saving, setSaving] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [message, setMessage] = useState({ type: "", text: "" });

  useEffect(() => {
    if (!user) {
      setStats(null);
      return;
    }
    setFullName(user.full_name || "");
    setAge(user.age !== null && user.age !== undefined ? String(user.age) : "");
    setPreferredPosition(user.preferred_position || "JOLLY");
    setCity(user.city || "Modena");
    setPreferredPlayTime(user.preferred_play_time || "");
    setPreferredPlayDays(user.preferred_play_days || "");
    setSkillLevel(user.skill_level || "");
    setNotifyOpenMatches(Boolean(user.notify_open_matches));
    setTelegramChatId(user.telegram_chat_id || "");
    authApi
      .stats()
      .then((data) => setStats(data))
      .catch(() => setStats(null));
  }, [user]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage({ type: "", text: "" });
    setSaving(true);
    try {
      await authApi.updatePreferences({
        full_name: fullName.trim(),
        age: age === "" ? null : Number(age),
        preferred_position: preferredPosition,
        city: city.trim(),
        preferred_play_time: preferredPlayTime || null,
        preferred_play_days: preferredPlayDays || null,
        skill_level: skillLevel || null,
        notify_open_matches: notifyOpenMatches,
        telegram_chat_id: telegramChatId.trim() || null,
      });
      await refreshUser();
      setMessage({ type: "success", text: "Profilo aggiornato con successo!" });
    } catch (err) {
      setMessage({ type: "error", text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      await logout();
      navigate("/");
    } finally {
      setLoggingOut(false);
    }
  };

  if (!user) {
    return (
      <div className="page-container" style={{ maxWidth: "680px" }}>
        <div className="card">
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", marginBottom: "0.55rem" }}>
            <User size={20} color="#0077ff" />
            <h1 className="card-title">Accedi per personalizzare il profilo</h1>
          </div>
          <p style={{ color: "var(--muted)", marginBottom: "1rem" }}>
            Effettua l&apos;accesso per modificare nome e cognome, età, ruolo preferito,
            localizzazione e preferenze di gioco.
          </p>
          <button type="button" className="btn btn-primary" onClick={() => navigate("/auth")}>
            Vai al Login
          </button>
        </div>
      </div>
    );
  }

  const currentRoleLabel =
    POSITION_OPTIONS.find((p) => p.value === user.preferred_position)?.label ||
    user.preferred_position;
  const currentLevelLabel =
    SKILL_LEVEL_OPTIONS.find((lvl) => lvl.value === user.skill_level)?.label || null;

  return (
    <div className="page-container" style={{ maxWidth: "780px" }}>
      {/* Intestazione Profilo */}
      <div className="card" style={{ marginBottom: "1.15rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
          <div className="profile-avatar">{getInitials(user.full_name)}</div>
          <div style={{ flex: 1, minWidth: "220px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
              <h1 className="page-title" style={{ fontSize: "1.45rem" }}>
                {user.full_name}
              </h1>
              <span className="badge badge-blue">
                {ROLE_LABELS[user.role] || user.role}
              </span>
            </div>
            <div style={{ color: "var(--muted)", fontSize: "0.9rem", marginTop: "0.15rem" }}>
              {user.email}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginTop: "0.65rem" }}>
              <span className="badge badge-green">Ruolo: {currentRoleLabel}</span>
              {currentLevelLabel && (
                <span className="badge badge-amber">
                  <Award size={12} />
                  Livello: {currentLevelLabel}
                </span>
              )}
              {user.age && <span className="badge badge-gray">{user.age} anni</span>}
              <span className="badge badge-gray">
                <MapPin size={12} />
                {user.city}
              </span>
              {user.preferred_play_time && (
                <span className="badge badge-blue">
                  <Clock size={12} />
                  {user.preferred_play_time}
                </span>
              )}
              {user.preferred_play_days && (
                <span className="badge badge-blue">
                  <Calendar size={12} />
                  {user.preferred_play_days}
                </span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Statistiche Giocatore */}
      {stats && (
        <div className="stats-grid">
          <div className="stat-card">
            <span className="stat-value">{stats.bookings_organized}</span>
            <span className="stat-label">Partite prenotate</span>
          </div>
          <div className="stat-card">
            <span className="stat-value">{stats.lobby_matches}</span>
            <span className="stat-label">Partite in lobby</span>
          </div>
          <div className="stat-card">
            <span className="stat-value">
              {stats.average_share !== null ? `€${stats.average_share.toFixed(2)}` : "—"}
            </span>
            <span className="stat-label">Quota media a testa</span>
          </div>
        </div>
      )}

      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      {/* Form Personalizzazione */}
      <form onSubmit={handleSubmit} className="card">
        <h2 className="card-title" style={{ marginBottom: "1rem" }}>
          Personalizza il tuo profilo
        </h2>

        <div className="grid-2" style={{ gap: "0.85rem" }}>
          <div className="form-group">
            <label className="form-label">Nome e Cognome</label>
            <input
              type="text"
              className="form-control"
              required
              minLength={2}
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="form-label">Età (facoltativa)</label>
            <input
              type="number"
              min={10}
              max={100}
              className="form-control"
              placeholder="Facoltativa (es. 24)"
              value={age}
              onChange={(e) => setAge(e.target.value)}
            />
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Ruolo preferito in campo</label>
          <div className="pill-row">
            {POSITION_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`pill-btn ${preferredPosition === opt.value ? "active" : ""}`}
                onClick={() => setPreferredPosition(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Livello di gioco (facoltativo)</label>
          <div className="pill-row">
            {SKILL_LEVEL_OPTIONS.map((lvl) => {
              const active = skillLevel === lvl.value;
              return (
                <button
                  key={lvl.value}
                  type="button"
                  className={`pill-btn ${active ? "active" : ""}`}
                  onClick={() => setSkillLevel(active ? "" : lvl.value)}
                >
                  {lvl.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Localizzazione (Città / Zona)</label>
          <input
            type="text"
            className="form-control"
            required
            minLength={2}
            maxLength={100}
            placeholder="Es. Modena"
            value={city}
            onChange={(e) => setCity(e.target.value)}
          />
        </div>

        <div className="form-group">
          <label className="form-label">Orario di gioco preferito (facoltativo)</label>
          <div className="pill-row">
            {PLAY_TIME_OPTIONS.map((slotLabel) => {
              const active = preferredPlayTime === slotLabel;
              return (
                <button
                  key={slotLabel}
                  type="button"
                  className={`pill-btn ${active ? "active" : ""}`}
                  onClick={() => setPreferredPlayTime(active ? "" : slotLabel)}
                >
                  {slotLabel}
                </button>
              );
            })}
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Giorni di gioco preferiti (facoltativo)</label>
          <div className="pill-row">
            {PLAY_DAY_OPTIONS.map((dayLabel) => {
              const active = preferredPlayDays === dayLabel;
              return (
                <button
                  key={dayLabel}
                  type="button"
                  className={`pill-btn ${active ? "active" : ""}`}
                  onClick={() => setPreferredPlayDays(active ? "" : dayLabel)}
                >
                  {dayLabel}
                </button>
              );
            })}
          </div>
        </div>

        <div className="card-subtle" style={{ marginBottom: "1rem" }}>
          <div className="form-group" style={{ marginBottom: "0.65rem" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={notifyOpenMatches}
                onChange={(e) => setNotifyOpenMatches(e.target.checked)}
              />
              <span>Avvisami quando in città manca il mio ruolo (&ldquo;Manca il Decimo&rdquo;)</span>
            </label>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Telegram Chat ID (facoltativo)</label>
            <input
              type="text"
              className="form-control"
              placeholder="Es. 123456789"
              value={telegramChatId}
              onChange={(e) => setTelegramChatId(e.target.value)}
            />
          </div>
        </div>

        <button type="submit" className="btn btn-primary btn-lg" disabled={saving}>
          <Save size={18} />
          {saving ? "Salvataggio..." : "Salva Profilo"}
        </button>
      </form>

      {/* Uscita account */}
      <div style={{ marginTop: "1.25rem" }}>
        <button
          type="button"
          className="btn btn-logout-red btn-lg"
          style={{ width: "100%" }}
          disabled={loggingOut}
          onClick={handleLogout}
        >
          <LogOut size={18} />
          {loggingOut ? "Uscita in corso..." : "Esci"}
        </button>
      </div>
    </div>
  );
}
