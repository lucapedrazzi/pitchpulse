import { useCallback, useEffect, useState } from "react";
import { centersApi } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";

export default function AdminPage() {
  const { user, loading } = useAuth();
  const [centers, setCenters] = useState([]);
  const [feedback, setFeedback] = useState({ type: "", text: "" });

  const loadCenters = useCallback(async () => {
    if (!user || user.role !== "PLATFORM_ADMIN") return;
    try {
      const data = await centersApi.listAllAdmin();
      setCenters(data);
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  }, [user]);

  useEffect(() => {
    loadCenters();
  }, [loadCenters]);

  if (loading) {
    return (
      <div className="page-container">
        <p style={{ color: "var(--muted)" }}>Verifica sessione in corso...</p>
      </div>
    );
  }

  if (!user || user.role !== "PLATFORM_ADMIN") {
    return (
      <div className="page-container">
        <div className="alert alert-error">Accesso riservato al PLATFORM_ADMIN.</div>
      </div>
    );
  }

  const handleStatus = async (centerId, status) => {
    try {
      await centersApi.updatePartnership(centerId, status);
      setFeedback({ type: "success", text: `Stato collaborazione aggiornato a ${status}.` });
      loadCenters();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  const handleDelete = async (centerId) => {
    try {
      await centersApi.remove(centerId);
      setFeedback({ type: "info", text: "Centro sportivo rimosso." });
      loadCenters();
    } catch (err) {
      setFeedback({ type: "error", text: err.message });
    }
  };

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Pannello Admin — Collaborazione Centri</h1>
          <p className="page-subtitle">
            Approva o sospendi l&apos;affiliazione dei centri sportivi cittadini sulla mappa pubblica.
          </p>
        </div>
      </div>

      {feedback.text && <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>}

      <div className="grid-auto">
        {centers.map((c) => (
          <div key={c.id} className="card">
            <div className="card-header">
              <h3 className="card-title">{c.name}</h3>
              <span
                className={`badge ${
                  c.partnership_status === "APPROVED"
                    ? "badge-green"
                    : c.partnership_status === "PENDING"
                      ? "badge-amber"
                      : "badge-red"
                }`}
              >
                {c.partnership_status}
              </span>
            </div>
            <p style={{ fontSize: "0.86rem", color: "var(--muted)", marginBottom: "0.9rem" }}>
              {c.address} ({c.latitude.toFixed(4)}, {c.longitude.toFixed(4)})
            </p>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {c.partnership_status !== "APPROVED" && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleStatus(c.id, "APPROVED")}
                >
                  Approva Collaborazione
                </button>
              )}
              {c.partnership_status === "APPROVED" && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleStatus(c.id, "SUSPENDED")}
                >
                  Sospendi
                </button>
              )}
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={() => handleDelete(c.id)}
              >
                Elimina
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
