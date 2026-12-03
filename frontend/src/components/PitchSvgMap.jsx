const SEVERITY_COLORS = {
  LOW: "#facc15",
  NIGHT_BLOCK: "#38bdf8",
  SECTOR_BLOCK: "#fb923c",
  TOTAL_BLOCK: "#ef4444",
};

/**
 * Mappa vettoriale <svg> del campo da calcio in coordinate percentuali [0..100].
 * Mostra le guide dei settori divisibili (33%, 50%, 66%) e consente il click preciso per i guasti.
 */
export default function PitchSvgMap({
  tickets = [],
  interactive = false,
  selectedPoint = null,
  onSelectPoint = null,
}) {
  const handleSvgClick = (event) => {
    if (!interactive || !onSelectPoint) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const rawX = ((event.clientX - rect.left) / rect.width) * 100;
    const rawY = ((event.clientY - rect.top) / rect.height) * 100;
    onSelectPoint({
      coord_x: Number(Math.max(0, Math.min(100, rawX)).toFixed(1)),
      coord_y: Number(Math.max(0, Math.min(100, rawY)).toFixed(1)),
    });
  };

  return (
    <div>
      <svg
        viewBox="0 0 100 65"
        onClick={handleSvgClick}
        style={{
          width: "100%",
          height: "auto",
          borderRadius: "10px",
          border: "1px solid var(--border)",
          cursor: interactive ? "crosshair" : "default",
          display: "block",
          background: "#14532d",
        }}
      >
        {/* Bande alternate del manto erboso */}
        <rect x="0" y="0" width="20" height="65" fill="#166534" />
        <rect x="20" y="0" width="20" height="65" fill="#15803d" />
        <rect x="40" y="0" width="20" height="65" fill="#166534" />
        <rect x="60" y="0" width="20" height="65" fill="#15803d" />
        <rect x="80" y="0" width="20" height="65" fill="#166534" />

        {/* Linee regolamentari */}
        <g stroke="rgba(255,255,255,0.85)" strokeWidth="0.6" fill="none">
          <rect x="3" y="3" width="94" height="59" />
          <line x1="50" y1="3" x2="50" y2="62" />
          <circle cx="50" cy="32.5" r="8" />
          <circle cx="50" cy="32.5" r="0.7" fill="#fff" />
          {/* Area Nord (sinistra: 0..33%) */}
          <rect x="3" y="16" width="13" height="33" />
          <rect x="3" y="24" width="5" height="17" />
          {/* Area Sud (destra: 66..100%) */}
          <rect x="84" y="16" width="13" height="33" />
          <rect x="92" y="24" width="5" height="17" />
        </g>

        {/* Guide divisioni modulari (2x7 al 50% e 3x5 al 33% / 66%) */}
        <g stroke="rgba(250, 204, 21, 0.45)" strokeWidth="0.45" strokeDasharray="1.5 1.5">
          <line x1="33" y1="3" x2="33" y2="62" />
          <line x1="66" y1="3" x2="66" y2="62" />
        </g>
        {/* Etichette settori con sfondo scuro per evitare sovrapposizioni con linee bianche */}
        <g fontSize="2.2" fontWeight="600" textAnchor="middle">
          <rect x="5" y="4.5" width="26" height="4.2" rx="1" fill="rgba(15, 23, 42, 0.78)" />
          <text x="18" y="7.3" fill="rgba(255,255,255,0.92)">
            Settore A / Nord (0–33)
          </text>

          <rect x="38.5" y="56.2" width="23" height="4.2" rx="1" fill="rgba(15, 23, 42, 0.78)" />
          <text x="50" y="59" fill="rgba(255,255,255,0.92)">
            Settore B (33–66)
          </text>

          <rect x="69" y="4.5" width="26" height="4.2" rx="1" fill="rgba(15, 23, 42, 0.78)" />
          <text x="82" y="7.3" fill="rgba(255,255,255,0.92)">
            Settore C / Sud (66–100)
          </text>
        </g>

        {/* Pin dei ticket esistenti */}
        {tickets.map((t) => {
          const cx = t.coord_x;
          const cy = (t.coord_y / 100) * 65;
          const color = SEVERITY_COLORS[t.severity] || "#facc15";
          return (
            <g key={t.id}>
              <circle cx={cx} cy={cy} r="2.2" fill={color} stroke="#0f172a" strokeWidth="0.6">
                <title>{`${t.title} (${t.severity} - ${t.status})`}</title>
              </circle>
            </g>
          );
        })}

        {/* Cursore punto selezionato dall'utente per nuovo ticket */}
        {selectedPoint && (
          <g>
            <circle
              cx={selectedPoint.coord_x}
              cy={(selectedPoint.coord_y / 100) * 65}
              r="2.6"
              fill="none"
              stroke="#ffffff"
              strokeWidth="0.8"
            />
            <circle
              cx={selectedPoint.coord_x}
              cy={(selectedPoint.coord_y / 100) * 65}
              r="1.1"
              fill="#ef4444"
            />
          </g>
        )}
      </svg>

      <div
        style={{
          display: "flex",
          gap: "0.75rem",
          flexWrap: "wrap",
          marginTop: "0.5rem",
          fontSize: "0.78rem",
          color: "var(--muted)",
        }}
      >
        <span>🟡 Lieve (LOW)</span>
        <span>🔵 Solo Serale (NIGHT_BLOCK)</span>
        <span>🟠 Blocco Settore (SECTOR_BLOCK)</span>
        <span>🔴 Campo Inagibile (TOTAL_BLOCK)</span>
      </div>
    </div>
  );
}
