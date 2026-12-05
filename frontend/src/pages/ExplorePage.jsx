import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Map as MapIcon, MapPin } from "lucide-react";
import { centersApi, weatherApi } from "../api/client.js";
import { WeatherForecastCard } from "../components/WeatherWidget.jsx";
import { useLive } from "../context/LiveContext.jsx";

function getLocalDateIso(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getCenterMeta(center) {
  const formats = new Set();
  let minPrice = null;
  let hasCovered = false;
  const pitches = center.physical_pitches || [];

  pitches.forEach((pitch) => {
    if (pitch.is_covered) hasCovered = true;
    (pitch.configs || []).forEach((cfg) => {
      if (cfg.is_active) {
        formats.add(cfg.format);
        if (minPrice === null || cfg.price_per_hour < minPrice) {
          minPrice = cfg.price_per_hour;
        }
      }
    });
  });

  const hasMaint = pitches.some((p) => p.status === "MAINTENANCE");
  const hasLight = pitches.some((p) => p.status === "LIGHTING_FAULT");

  return {
    formats: Array.from(formats).sort((a, b) => a - b),
    minPrice,
    hasCovered,
    hasMaint,
    hasLight,
  };
}

export default function ExplorePage() {
  const { lastEvent } = useLive();
  const navigate = useNavigate();

  const [centers, setCenters] = useState([]);
  const [targetDate] = useState(() => getLocalDateIso(0));
  const [weather, setWeather] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadCenters = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await centersApi.listApproved();
      setCenters(data);
    } catch (err) {
      setError(err.message || "Errore nel caricamento dei centri sportivi.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCenters();
  }, [loadCenters]);

  const loadCityWeather = useCallback(async () => {
    if (!centers.length || !targetDate) {
      setWeather(null);
      return;
    }
    try {
      const data = await weatherApi.getForCenter(centers[0].id, targetDate, { next24h: true });
      setWeather(data);
    } catch {
      setWeather(null);
    }
  }, [centers, targetDate]);

  useEffect(() => {
    loadCityWeather();
  }, [loadCityWeather]);

  useEffect(() => {
    if (lastEvent && lastEvent.type === "PITCH_STATUS_CHANGED") {
      loadCenters();
    }
  }, [lastEvent, loadCenters]);

  return (
    <div className="page-container">
      {/* Hero foto panoramica campo da calcio */}
      <div className="hero-banner">
        <img
          src="/hero-pitch.jpg"
          alt="Campo da calcio verde con pallone nell'angolo"
          className="hero-banner-img"
        />
        <div className="hero-banner-overlay">
          <div className="hero-banner-content">
            <h1 className="hero-title">Prenota a Modena</h1>
            <p className="hero-subtitle">Scegli un centro sportivo per vedere campi e orari</p>
          </div>
          <button
            type="button"
            className="btn hero-btn-glass"
            onClick={() => navigate("/map")}
          >
            <MapIcon size={18} />
            Vedi sulla mappa
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {/* Lista Centri Sportivi subito visibile (stile Playtomic) */}
      {loading ? (
        <div className="card">
          <p style={{ color: "var(--muted)" }}>Caricamento centri sportivi...</p>
        </div>
      ) : centers.length === 0 ? (
        <div className="card">
          <p style={{ color: "var(--muted)" }}>Nessun centro sportivo disponibile al momento.</p>
        </div>
      ) : (
        <div className="club-grid">
          {centers.map((center) => {
            const meta = getCenterMeta(center);
            const openCenter = () => navigate(`/centers/${center.id}?date=${targetDate}`);
            return (
              <div
                key={center.id}
                className="card club-card"
                onClick={openCenter}
                style={{
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.85rem",
                }}
              >
                <div className="card-header" style={{ marginBottom: 0 }}>
                  <h2 className="card-title" style={{ fontSize: "1.18rem" }}>
                    {center.name}
                  </h2>
                  {meta.hasMaint ? (
                    <span className="badge badge-red">Manutenzione</span>
                  ) : meta.hasLight ? (
                    <span className="badge badge-amber">Guasto Fari</span>
                  ) : (
                    <span className="badge badge-green">Operativo</span>
                  )}
                </div>

                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.4rem",
                    color: "var(--muted)",
                    fontSize: "0.9rem",
                  }}
                >
                  <MapPin size={16} />
                  <span>{center.address}</span>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                  {meta.formats.map((f) => (
                    <span key={f} className="badge badge-blue">
                      Calcio a {f}
                    </span>
                  ))}
                  {meta.hasCovered && <span className="badge badge-green">Coperto</span>}
                  {meta.minPrice !== null && (
                    <span className="badge badge-gray">da €{meta.minPrice.toFixed(0)}/h</span>
                  )}
                </div>

                <div
                  style={{
                    display: "flex",
                    gap: "0.65rem",
                    marginTop: "auto",
                    paddingTop: "0.35rem",
                  }}
                >
                  <button
                    type="button"
                    className="btn btn-primary btn-lg"
                    style={{ flex: 1 }}
                    onClick={(e) => {
                      e.stopPropagation();
                      openCenter();
                    }}
                  >
                    Scegli campo
                    <ArrowRight size={18} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-lg"
                    onClick={(e) => {
                      e.stopPropagation();
                      navigate(`/map?center=${center.id}`);
                    }}
                    title="Vedi posizione sulla mappa"
                  >
                    <MapIcon size={18} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Meteo Modena stile iOS/Android in fondo alla pagina (dalla ora corrente +24h) */}
      <WeatherForecastCard
        title="Meteo Modena"
        targetDate={targetDate}
        weather={weather}
        rolling24h={true}
        style={{ marginTop: "1.5rem" }}
      />
    </div>
  );
}
