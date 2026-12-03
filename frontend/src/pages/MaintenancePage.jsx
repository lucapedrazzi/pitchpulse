import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { centersApi, ticketsApi } from "../api/client.js";
import PitchSvgMap from "../components/PitchSvgMap.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";

const CATEGORY_LABELS = {
  TURF: "Manto Erboso / Sintetico",
  LIGHTING: "Illuminazione / Fari",
  NETS: "Reti & Porte",
  LOCKERS: "Spogliatoi / Docce",
};

const SEVERITY_BADGES = {
  LOW: "badge-amber",
  NIGHT_BLOCK: "badge-blue",
  SECTOR_BLOCK: "badge-amber",
  TOTAL_BLOCK: "badge-red",
};

export default function MaintenancePage() {
  const { user } = useAuth();
  const { lastEvent } = useLive();
  const navigate = useNavigate();

  const [centers, setCenters] = useState([]);
  const [selectedCenterId, setSelectedCenterId] = useState("");
  const [selectedPitchId, setSelectedPitchId] = useState("");
  const [tickets, setTickets] = useState([]);

  const [selectedPoint, setSelectedPoint] = useState({ coord_x: 50, coord_y: 50 });
  const [category, setCategory] = useState("TURF");
  const [severity, setSeverity] = useState("LOW");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [photoFile, setPhotoFile] = useState(null);
  const fileInputRef = useRef(null);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState({ type: "", text: "" });

  const loadCenters = useCallback(async () => {
    try {
      const data = await centersApi.listApproved();
      setCenters(data);
      if (data.length > 0 && !selectedCenterId) {
        setSelectedCenterId(String(data[0].id));
        if (data[0].physical_pitches?.length > 0) {
          setSelectedPitchId(String(data[0].physical_pitches[0].id));
        }
      }
    } catch (err) {
      setFeedback({ type: "error", text: err.message || "Errore nel caricamento dei centri." });
    }
  }, [selectedCenterId]);

  const loadTickets = useCallback(async () => {
    if (!selectedPitchId) {
      setTickets([]);
      return;
    }
    try {
      const data = await ticketsApi.list({ physical_pitch_id: selectedPitchId });
      setTickets(data);
    } catch (err) {
      setFeedback({ type: "error", text: err.message || "Errore nel caricamento dei ticket." });
    }
  }, [selectedPitchId]);

  useEffect(() => {
    loadCenters();
  }, [loadCenters]);

  useEffect(() => {
    loadTickets();
  }, [loadTickets]);

  useEffect(() => {
    if (lastEvent && lastEvent.type === "PITCH_STATUS_CHANGED") {
      loadTickets();
      loadCenters();
    }
  }, [lastEvent, loadTickets, loadCenters]);

  const currentCenter = centers.find((c) => String(c.id) === String(selectedCenterId)) || null;
  const pitches = currentCenter?.physical_pitches || [];
  const isStaff =
    user &&
    currentCenter &&
    (user.role === "PLATFORM_ADMIN" ||
      (user.role === "CENTER_MANAGER" && currentCenter.manager_id === user.id));

  const handleCenterChange = (newCenterId) => {
    setSelectedCenterId(newCenterId);
    const nextCenter = centers.find((c) => String(c.id) === String(newCenterId));
    const firstPitch = nextCenter?.physical_pitches?.[0];
    setSelectedPitchId(firstPitch ? String(firstPitch.id) : "");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!user) {
      navigate("/auth");
      return;
    }
    if (!selectedPitchId) return;

    setSubmitting(true);
    setFeedback({ type: "", text: "" });
    try {
      const formData = new FormData();
      formData.append("physical_pitch_id", selectedPitchId);
      formData.append("category", category);
      formData.append("title", title);
      formData.append("description", description);
      formData.append("coord_x", String(selectedPoint.coord_x));
      formData.append("coord_y", String(selectedPoint.coord_y));
      formData.append("severity", isStaff ? severity : "LOW");
      if (photoFile) {
        formData.append("photo", photoFile);
      }

      await ticketsApi.createFormData(formData);
      setTitle("");
      setDescription("");
      setPhotoFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      setFeedback({ type: "success", text: "Segnalazione guasto inviata e registrata!" });
      await Promise.all([loadTickets(), loadCenters()]);
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteTicket = async (id) => {
    try {
      await ticketsApi.remove(id);
      setFeedback({ type: "info", text: "Ticket eliminato." });
      await Promise.all([loadTickets(), loadCenters()]);
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Segnalazione Guasti &amp; Stato Impianti</h1>
          <p className="page-subtitle">
            Clicca esattamente sul punto danneggiato del campo SVG e allega una foto dal bordo campo.
          </p>
        </div>
      </div>

      <div className="card filters-bar">
        <div className="form-group" style={{ marginBottom: 0, minWidth: "240px" }}>
          <label className="form-label">Centro Sportivo</label>
          <select
            className="form-control"
            value={selectedCenterId}
            onChange={(e) => handleCenterChange(e.target.value)}
            disabled={centers.length === 0}
          >
            {centers.length === 0 ? (
              <option value="">Nessun centro disponibile</option>
            ) : (
              centers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))
            )}
          </select>
        </div>
        <div className="form-group" style={{ marginBottom: 0, minWidth: "240px" }}>
          <label className="form-label">Terreno Fisico</label>
          <select
            className="form-control"
            value={selectedPitchId}
            onChange={(e) => setSelectedPitchId(e.target.value)}
            disabled={pitches.length === 0}
          >
            {pitches.length === 0 ? (
              <option value="">Nessun terreno disponibile</option>
            ) : (
              pitches.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.status})
                </option>
              ))
            )}
          </select>
        </div>
      </div>

      {feedback.text && <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>}

      <div className="grid-2" style={{ marginBottom: "1.5rem" }}>
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Mappa SVG del Terreno</h2>
            <span className="badge badge-blue">
              Punto: X={selectedPoint.coord_x}% · Y={selectedPoint.coord_y}%
            </span>
          </div>
          <PitchSvgMap
            tickets={tickets.filter((t) => t.status !== "RESOLVED")}
            interactive
            selectedPoint={selectedPoint}
            onSelectPoint={setSelectedPoint}
          />
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Nuova Segnalazione Guasto</h2>
          </div>
          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label className="form-label">Categoria</label>
              <select
                className="form-control"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                {Object.entries(CATEGORY_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            {isStaff && (
              <div className="form-group">
                <label className="form-label">Impatto Immediato (Solo Staff)</label>
                <select
                  className="form-control"
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                >
                  <option value="LOW">LOW — Avviso senza blocchi</option>
                  <option value="NIGHT_BLOCK">NIGHT_BLOCK — Blocca slot serali (&ge;18:00)</option>
                  <option value="SECTOR_BLOCK">SECTOR_BLOCK — Blocca solo il settore SVG</option>
                  <option value="TOTAL_BLOCK">TOTAL_BLOCK — Terreno inagibile</option>
                </select>
              </div>
            )}

            <div className="form-group">
              <label className="form-label">Titolo sintetico</label>
              <input
                type="text"
                className="form-control"
                placeholder="Es. Torre faro Nord fulminata"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                minLength={3}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Descrizione</label>
              <textarea
                rows={3}
                className="form-control"
                placeholder="Descrivi il problema riscontrato..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                required
                minLength={5}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Foto del guasto (JPG/PNG/WEBP, max 5 MB)</label>
              <input
                ref={fileInputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.webp"
                className="form-control"
                onChange={(e) => setPhotoFile(e.target.files?.[0] || null)}
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting || !selectedPitchId}
            >
              {submitting ? "Invio in corso..." : "Invia Segnalazione"}
            </button>
          </form>
        </div>
      </div>

      {/* Storico Ticket del Terreno */}
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Ticket registrati sul campo ({tickets.length})</h2>
        </div>
        {tickets.length === 0 ? (
          <p style={{ color: "var(--muted)" }}>Nessun guasto segnalato su questo terreno.</p>
        ) : (
          <div className="grid-auto">
            {tickets.map((t) => (
              <div key={t.id} className="card-subtle">
                <div className="card-header" style={{ marginBottom: "0.35rem" }}>
                  <span className={`badge ${SEVERITY_BADGES[t.severity] || "badge-gray"}`}>
                    {t.severity}
                  </span>
                  <span className="badge badge-gray">{t.status}</span>
                </div>
                <strong style={{ display: "block", marginBottom: "0.25rem" }}>{t.title}</strong>
                <p style={{ fontSize: "0.84rem", color: "var(--muted)", marginBottom: "0.4rem" }}>
                  {t.description}
                </p>
                <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                  Segnalato da {t.reporter_name} · Posizione SVG ({t.coord_x}%, {t.coord_y}%)
                </div>
                {t.photo_url && (
                  <img src={t.photo_url} alt={t.title} className="ticket-photo" />
                )}
                {user &&
                  (isStaff || (t.reporter_id === user.id && t.status === "OPEN")) && (
                    <div style={{ marginTop: "0.6rem" }}>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleDeleteTicket(t.id)}
                      >
                        Elimina Ticket
                      </button>
                    </div>
                  )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
