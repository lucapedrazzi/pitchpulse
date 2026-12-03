import { useState } from "react";
import { X } from "lucide-react";
import { bookingsApi } from "../api/client.js";

export default function BookingModal({
  center,
  configAvailability,
  slot,
  onClose,
  onSuccess,
}) {
  const [openLobby, setOpenLobby] = useState(false);
  const [missingPlayers, setMissingPlayers] = useState(1);
  const [neededPosition, setNeededPosition] = useState("PORTIERE");
  const [neededRoles, setNeededRoles] = useState("1 Portiere");
  const [pricePerPlayer, setPricePerPlayer] = useState(
    Number((configAvailability.price_per_hour / (configAvailability.format * 2)).toFixed(1))
  );
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const startLabel = new Date(slot.start_time).toLocaleString("it-IT", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const created = await bookingsApi.create({
        pitch_config_id: configAvailability.pitch_config_id,
        start_time: slot.start_time,
        end_time: slot.end_time,
        open_lobby: openLobby,
        missing_players: openLobby ? Number(missingPlayers) : 0,
        needed_position: openLobby ? neededPosition : "ANY",
        needed_roles: openLobby ? neededRoles : null,
        price_per_player: openLobby ? Number(pricePerPlayer) : null,
        notes: notes || null,
      });
      onSuccess(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Conferma Prenotazione</h2>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
              {center.name} · {configAvailability.label}
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="card-subtle" style={{ marginBottom: "0.9rem", fontSize: "0.88rem" }}>
          <div>
            <strong>Orario (UTC):</strong> {startLabel} (1 ora)
          </div>
          <div>
            <strong>Formato:</strong> Calcio a {configAvailability.format} ·{" "}
            <strong>Tariffa:</strong> €{configAvailability.price_per_hour.toFixed(2)}/h
          </div>
        </div>

        {configAvailability.requires_approval && (
          <div className="alert alert-amber">
            <strong>Divisione su richiesta:</strong> questo sotto-campo deriva dal terreno a 11.
            La richiesta verrà inviata al gestore che confermerà in base alla disponibilità di
            porte mobili e reti divisorie.
          </div>
        )}

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={openLobby}
                onChange={(e) => setOpenLobby(e.target.checked)}
              />
              <span>Apri annuncio sulla bacheca &ldquo;Manca il Decimo!&rdquo;</span>
            </label>
          </div>

          {openLobby && (
            <div className="card-subtle" style={{ marginBottom: "0.85rem" }}>
              <div className="form-group">
                <label className="form-label">Giocatori mancanti</label>
                <input
                  type="number"
                  min={1}
                  max={21}
                  className="form-control"
                  value={missingPlayers}
                  onChange={(e) => setMissingPlayers(e.target.value)}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">Ruolo prioritario cercato (Notifica Observer)</label>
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
                <small style={{ color: "var(--muted)", fontSize: "0.76rem" }}>
                  I giocatori iscritti a {center.city} con questo ruolo riceveranno una notifica live.
                </small>
              </div>
              <div className="form-group">
                <label className="form-label">Dettagli ruoli cercati (testo libero)</label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="Es. 1 Portiere, 1 Difensore"
                  value={neededRoles}
                  onChange={(e) => setNeededRoles(e.target.value)}
                />
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Quota stimata per giocatore (€)</label>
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
            <label className="form-label">Note per il centro o per i giocatori (opzionale)</label>
            <textarea
              rows={2}
              className="form-control"
              placeholder="Es. Livello amatoriale, portiamo noi i palloni"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.6rem" }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Annulla
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting
                ? "Invio in corso..."
                : configAvailability.requires_approval
                  ? "Invia Richiesta Divisione"
                  : "Prenota Ora"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
