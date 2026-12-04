import { useEffect, useRef } from "react";
import L from "leaflet";

const MODENA_CENTER = [44.632, 10.93];

function getCenterHealthColor(center) {
  const pitches = center.physical_pitches || [];
  if (pitches.some((p) => p.status === "MAINTENANCE")) return "#ef4444";
  if (pitches.some((p) => p.status === "LIGHTING_FAULT")) return "#f59e0b";
  return "#10b981";
}

/**
 * Wrapper diretto su Leaflet.js per mostrare i centri sportivi di Modena
 * oppure selezionare le coordinate di un nuovo impianto in pickMode.
 */
export default function ModenaMap({
  centers = [],
  selectedCenterId = null,
  onSelectCenter = null,
  pickMode = false,
  pickedCoords = null,
  onPickCoords = null,
  height = "360px",
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerGroupRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current).setView(MODENA_CENTER, 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    const resizeObserver = new ResizeObserver(() => {
      map.invalidateSize();
    });
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !pickMode || !onPickCoords) return;

    const handleClick = (e) => {
      onPickCoords({
        latitude: Number(e.latlng.lat.toFixed(5)),
        longitude: Number(e.latlng.lng.toFixed(5)),
      });
    };
    map.on("click", handleClick);
    return () => {
      map.off("click", handleClick);
    };
  }, [pickMode, onPickCoords]);

  useEffect(() => {
    const group = layerGroupRef.current;
    const map = mapRef.current;
    if (!group || !map) return;

    group.clearLayers();

    centers.forEach((center) => {
      const isSelected = center.id === selectedCenterId;
      const fillColor = getCenterHealthColor(center);
      const marker = L.circleMarker([center.latitude, center.longitude], {
        radius: isSelected ? 12 : 9,
        color: isSelected ? "#ffffff" : "#0b1120",
        weight: isSelected ? 3 : 2,
        fillColor,
        fillOpacity: 0.92,
      });

      const formats = new Set();
      (center.physical_pitches || []).forEach((pitch) => {
        (pitch.configs || []).forEach((cfg) => {
          if (cfg.is_active) formats.add(`a ${cfg.format}`);
        });
      });

      marker.bindPopup(
        `<div style="color:#0f172a;font-size:13px;">
          <strong>${center.name}</strong><br/>
          <span>${center.address}</span><br/>
          <small>Formati: ${Array.from(formats).join(", ") || "N/D"}</small>
        </div>`
      );

      marker.on("click", () => {
        if (onSelectCenter) onSelectCenter(center.id);
      });

      marker.addTo(group);

      if (isSelected) {
        map.panTo([center.latitude, center.longitude], { animate: true });
      }
    });

    if (pickMode && pickedCoords) {
      L.circleMarker([pickedCoords.latitude, pickedCoords.longitude], {
        radius: 10,
        color: "#ffffff",
        weight: 2,
        fillColor: "#38bdf8",
        fillOpacity: 0.95,
      })
        .bindPopup("Posizione selezionata per il nuovo centro")
        .addTo(group);
    }
  }, [centers, selectedCenterId, onSelectCenter, pickMode, pickedCoords]);

  return (
    <div
      ref={containerRef}
      style={{
        width: "100%",
        height,
        borderRadius: "10px",
        overflow: "hidden",
        border: "1px solid var(--border)",
        cursor: pickMode ? "crosshair" : "grab",
      }}
    />
  );
}
