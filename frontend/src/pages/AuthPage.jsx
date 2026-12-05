import { useState } from "react";
import { useNavigate } from "react-router-dom";
import GoogleAuthButton from "../components/GoogleAuthButton.jsx";
import { useAuth } from "../context/AuthContext.jsx";

const DEMO_ACCOUNTS = [
  { label: "Giocatore 1 (Luca)", email: "luca@studenti.unimore.it" },
  { label: "Giocatore 2 (Matteo · Portiere)", email: "matteo@studenti.unimore.it" },
  { label: "Gestore CUS Modena", email: "gestore.cus@pitchpulse.it" },
  { label: "Admin Rete", email: "admin@pitchpulse.it" },
];

export default function AuthPage() {
  const { login, register, loginWithGoogle } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState("PLAYER");
  const [preferredPosition, setPreferredPosition] = useState("JOLLY");
  const [city, setCity] = useState("Modena");
  const [notifyOpenMatches, setNotifyOpenMatches] = useState(true);
  const [telegramChatId, setTelegramChatId] = useState("");
  const [error, setError] = useState("");
  const [switchHint, setSwitchHint] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSwitchHint("");
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register({
          email,
          password,
          full_name: fullName,
          role,
          preferred_position: preferredPosition,
          city: city || "Modena",
          notify_open_matches: notifyOpenMatches,
          telegram_chat_id: telegramChatId || null,
        });
      }
      navigate("/");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const quickLogin = async (demoEmail) => {
    setError("");
    setSwitchHint("");
    setSubmitting(true);
    try {
      await login(demoEmail, "pitchpulse123");
      navigate("/");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleGoogleCredential = async (credential) => {
    setError("");
    setSwitchHint("");
    setSubmitting(true);
    try {
      await loginWithGoogle({
        credential,
        mode,
        role: mode === "register" ? role : "PLAYER",
        preferred_position: mode === "register" ? preferredPosition : "JOLLY",
        city: mode === "register" ? city || "Modena" : "Modena",
        notify_open_matches: mode === "register" ? notifyOpenMatches : true,
      });
      navigate("/");
    } catch (err) {
      const msg = err.message || "";
      setError(msg);
      if (mode === "login" && msg.toLowerCase().includes("non esistente")) {
        setSwitchHint("register");
      } else if (mode === "register" && msg.toLowerCase().includes("esiste già")) {
        setSwitchHint("login");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="page-container" style={{ maxWidth: "560px" }}>
      <div className="card">
        <div className="tabs" style={{ marginBottom: "1rem" }}>
          <button
            type="button"
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
              setSwitchHint("");
            }}
          >
            Accedi
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => {
              setMode("register");
              setError("");
              setSwitchHint("");
            }}
          >
            Registrati
          </button>
        </div>

        {error && (
          <div
            className="alert alert-error"
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
              gap: "0.55rem",
            }}
          >
            <span>{error}</span>
            {switchHint === "register" && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  setMode("register");
                  setError("");
                  setSwitchHint("");
                }}
              >
                Registrati ora &rarr;
              </button>
            )}
            {switchHint === "login" && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  setMode("login");
                  setError("");
                  setSwitchHint("");
                }}
              >
                Vai ad Accedi &rarr;
              </button>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          {mode === "register" && (
            <>
              <div className="form-group">
                <label className="form-label">Nome e Cognome</label>
                <input
                  type="text"
                  className="form-control"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Tipo Account</label>
                <select
                  className="form-control"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                >
                  <option value="PLAYER">Giocatore</option>
                  <option value="CENTER_MANAGER">Gestore Centro Sportivo</option>
                </select>
              </div>
              <div className="grid-2" style={{ gap: "0.65rem" }}>
                <div className="form-group">
                  <label className="form-label">Ruolo Preferito in Campo</label>
                  <select
                    className="form-control"
                    value={preferredPosition}
                    onChange={(e) => setPreferredPosition(e.target.value)}
                  >
                    <option value="PORTIERE">Portiere</option>
                    <option value="DIFENSORE">Difensore</option>
                    <option value="CENTROCAMPISTA">Centrocampista</option>
                    <option value="ATTACCANTE">Attaccante</option>
                    <option value="JOLLY">Jolly (Qualsiasi ruolo)</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Città</label>
                  <input
                    type="text"
                    className="form-control"
                    required
                    minLength={2}
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                  />
                </div>
              </div>
              <div className="form-group">
                <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.88rem", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={notifyOpenMatches}
                    onChange={(e) => setNotifyOpenMatches(e.target.checked)}
                  />
                  <span>Avvisami quando in città manca il mio ruolo (&ldquo;Manca il Decimo&rdquo;)</span>
                </label>
              </div>
            </>
          )}

          <div className="form-group">
            <label className="form-label">Email</label>
            <input
              type="email"
              className="form-control"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="form-label">Password</label>
            <input
              type="password"
              className="form-control"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {mode === "register" && (
            <div className="form-group">
              <label className="form-label">Telegram Chat ID (opzionale per notifiche Bot)</label>
              <input
                type="text"
                className="form-control"
                placeholder="Es. 123456789"
                value={telegramChatId}
                onChange={(e) => setTelegramChatId(e.target.value)}
              />
            </div>
          )}

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={submitting}>
            {submitting
              ? "Attendere..."
              : mode === "login"
                ? "Accedi a PitchPulse"
                : "Crea Account"}
          </button>
        </form>

        <GoogleAuthButton
          mode={mode}
          disabled={submitting}
          onCredential={handleGoogleCredential}
        />

        <div className="card-subtle" style={{ marginTop: "1.25rem" }}>
          <div style={{ fontSize: "0.84rem", fontWeight: 700, marginBottom: "0.5rem" }}>
            Accesso Rapido Demo (Modena — password: <code>pitchpulse123</code>)
          </div>
          <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={submitting}
                onClick={() => quickLogin(acc.email)}
              >
                {acc.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
