import { useCallback, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, MapPin } from "lucide-react";
import { centersApi } from "../api/client.js";
import ModenaMap from "../components/ModenaMap.jsx";

export default function MapPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const initialCenterId = searchParams.get("center")
    ? Number(searchParams.get("center"))
    : null;

  const [centers, setCenters] = useState([]);
  const [selectedCenterId, setSelectedCenterId] = useState(initialCenterId);
  const [formatFilter, setFormatFilter] = useState("");
  const [coveredFilter, setCoveredFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadCenters = useCallback(async () => {
    setLoading(true);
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
      setError(err.message || "Errore nel caricamento della mappa.");
    } finally {
      setLoading(false);
    }
  }, [formatFilter, coveredFilter]);

  useEffect(() => {
    loadCenters();
  }, [loadCenters]);

  const selectedCenter = centers.find((c) => c.id === selectedCenterId) || null;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Mappa Centri a Modena</h1>
          <p className="page-subtitle">Tocca un marker per vedere l&apos;impianto e prenotare</p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: "1rem", display: "flex", flexWrap: "wrap", gap: "0.75rem", justifyContent: "space-between" }}>
        <div className="pill-row">
          {[
            { value: "", label: "Tutti i formati" },
            { value: "5", label: "a 5" },
            { value: "7", label: "a 7" },
            { value: "9", label: "a 9" },
            { value: "11", label: "a 11" },
          ].map((item) => (
            <button
              key={item.label}
              type="button"
              className={`pill-btn ${formatFilter === item.value ? "active" : ""}`}
              onClick={() => setFormatFilter(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>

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
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: "1rem" }}>
        {loading ? (
          <p style={{ color: "var(--muted)" }}>Caricamento mappa...</p>
        ) : (
          <ModenaMap
            centers={centers}
            selectedCenterId={selectedCenterId}
            onSelectCenter={setSelectedCenterId}
            height="460px"
          />
        )}
      </div>

      {selectedCenter && (
        <div
          className="card"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "1rem",
          }}
        >
          <div>
            <h2 className="card-title">{selectedCenter.name}</h2>
            <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", color: "var(--muted)", marginTop: "0.25rem" }}>
              <MapPin size={16} />
              <span>{selectedCenter.address}</span>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-primary btn-lg"
            onClick={() => navigate(`/centers/${selectedCenter.id}`)}
          >
            Prenota in questo centro
            <ArrowRight size={18} />
          </button>
        </div>
      )}
    </div>
  );
}
