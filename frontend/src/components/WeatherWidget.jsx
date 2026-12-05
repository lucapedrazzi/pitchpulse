import { Umbrella } from "lucide-react";
import { formatTimeRome, getRomeHour } from "../utils/datetime.js";

/**
 * Determina se l'ora locale italiana (Europe/Rome) corrisponde alla fascia notturna
 * in base al mese per Modena, così le previsioni serali/notturne mostrano la luna invece del sole.
 */
export function isNightHour(hour, targetDate) {
  let month = new Date().getMonth() + 1;
  if (typeof targetDate === "string" && /^\d{4}-\d{2}-\d{2}/.test(targetDate)) {
    month = Number(targetDate.slice(5, 7)) || month;
  }

  if (month === 11 || month === 12 || month === 1 || month === 2) {
    return hour >= 17 || hour < 7;
  }
  if (month === 3 || month === 4 || month === 9 || month === 10) {
    return hour >= 19 || hour < 6;
  }
  return hour >= 20 || hour < 5;
}

function SunShape({ cx = 20, cy = 20, r = 7.5, rayOuter = 13.5, rayInner = 10.5 }) {
  const angles = [0, 45, 90, 135, 180, 225, 270, 315];
  return (
    <g>
      <circle cx={cx} cy={cy} r={r} fill="#fde047" stroke="#f59e0b" strokeWidth="1" />
      {angles.map((deg) => {
        const rad = (deg * Math.PI) / 180;
        return (
          <line
            key={deg}
            x1={cx + Math.cos(rad) * rayInner}
            y1={cy + Math.sin(rad) * rayInner}
            x2={cx + Math.cos(rad) * rayOuter}
            y2={cy + Math.sin(rad) * rayOuter}
            stroke="#fde047"
            strokeWidth="2.1"
            strokeLinecap="round"
          />
        );
      })}
    </g>
  );
}

function MoonShape({ offsetX = 0, offsetY = 0, scale = 1 }) {
  return (
    <g transform={`translate(${offsetX}, ${offsetY}) scale(${scale})`}>
      {/* Falce lunare luminosa scoperta */}
      <path
        d="M23.8 9.2a10.6 10.6 0 1 0 9.4 15.5 9.2 9.2 0 0 1-9.4-15.5Z"
        fill="#fef08a"
        stroke="#fde047"
        strokeWidth="0.9"
        strokeLinejoin="round"
      />
      {/* Piccole stelle attorno alla luna */}
      <circle cx="30" cy="12" r="1.2" fill="#ffffff" opacity="0.95" />
      <circle cx="33" cy="17.5" r="0.85" fill="#e0f2fe" opacity="0.85" />
    </g>
  );
}

function CloudShape({ fill = "#ffffff", stroke = "#cbd5e1", dy = 0 }) {
  return (
    <g transform={`translate(0, ${dy})`}>
      <path
        d="M11.5 29h17.2a5.8 5.8 0 0 0 .8-11.55 7.4 7.4 0 0 0-14.2-1.85A5.6 5.6 0 0 0 11.5 29Z"
        fill={fill}
        stroke={stroke}
        strokeWidth="0.9"
        strokeLinejoin="round"
      />
    </g>
  );
}

export function WeatherIcon({ code = 0, hour = 12, targetDate, size = 34 }) {
  const night = isNightHour(hour, targetDate);

  // Sereno (WMO 0)
  if (code === 0) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        {night ? <MoonShape /> : <SunShape />}
      </svg>
    );
  }

  // Poco nuvoloso / Parzialmente nuvoloso (WMO 1-2)
  if (code === 1 || code === 2) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        {night ? (
          <MoonShape offsetX={4} offsetY={-3} scale={0.78} />
        ) : (
          <SunShape cx={26} cy={14} r={5.6} rayInner={7.8} rayOuter={10.2} />
        )}
        <CloudShape fill="#f8fafc" stroke="#cbd5e1" dy={2} />
      </svg>
    );
  }

  // Nuvoloso / Coperto (WMO 3)
  if (code === 3) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        <g transform="translate(5, -5) scale(0.78)" opacity="0.88">
          <CloudShape fill="#cbd5e1" stroke="#94a3b8" />
        </g>
        <CloudShape fill="#ffffff" stroke="#cbd5e1" dy={2} />
      </svg>
    );
  }

  // Nebbia (WMO 45, 48)
  if (code === 45 || code === 48) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        <CloudShape fill="#e2e8f0" stroke="#94a3b8" dy={-3} />
        <line x1="9" y1="29" x2="31" y2="29" stroke="#e0f2fe" strokeWidth="2.2" strokeLinecap="round" />
        <line x1="12" y1="33.5" x2="28" y2="33.5" stroke="#bae6fd" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    );
  }

  // Pioviggine / Pioggia / Rovesci (WMO 51-57, 61-67, 80-82)
  if (
    (code >= 51 && code <= 57) ||
    (code >= 61 && code <= 67) ||
    (code >= 80 && code <= 82)
  ) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        <CloudShape fill="#e2e8f0" stroke="#94a3b8" dy={-3} />
        <line x1="14" y1="28.5" x2="12" y2="34.5" stroke="#38bdf8" strokeWidth="2.4" strokeLinecap="round" />
        <line x1="20.5" y1="28.5" x2="18.5" y2="35.5" stroke="#7dd3fc" strokeWidth="2.4" strokeLinecap="round" />
        <line x1="27" y1="28.5" x2="25" y2="34.5" stroke="#38bdf8" strokeWidth="2.4" strokeLinecap="round" />
      </svg>
    );
  }

  // Neve (WMO 71-77, 85-86)
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        <CloudShape fill="#f1f5f9" stroke="#cbd5e1" dy={-3} />
        {[
          [13.5, 31.5],
          [20.5, 34],
          [27, 31.5],
        ].map(([cx, cy]) => (
          <g key={`${cx}-${cy}`} stroke="#e0f2fe" strokeWidth="1.6" strokeLinecap="round">
            <line x1={cx - 2.3} y1={cy} x2={cx + 2.3} y2={cy} />
            <line x1={cx} y1={cy - 2.3} x2={cx} y2={cy + 2.3} />
            <line x1={cx - 1.6} y1={cy - 1.6} x2={cx + 1.6} y2={cy + 1.6} />
            <line x1={cx - 1.6} y1={cy + 1.6} x2={cx + 1.6} y2={cy - 1.6} />
          </g>
        ))}
      </svg>
    );
  }

  // Temporale (WMO >= 95)
  if (code >= 95) {
    return (
      <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
        <CloudShape fill="#94a3b8" stroke="#64748b" dy={-3} />
        <polygon
          points="21,26 16,32.5 20,32.5 18.2,37.5 25.2,30 21.2,30"
          fill="#facc15"
          stroke="#eab308"
          strokeWidth="0.6"
          strokeLinejoin="round"
        />
        <line x1="12.5" y1="28.5" x2="10.8" y2="33" stroke="#7dd3fc" strokeWidth="2" strokeLinecap="round" />
        <line x1="28.5" y1="28.5" x2="26.8" y2="33" stroke="#7dd3fc" strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }

  // Fallback variabile giorno/notte
  return (
    <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden="true">
      {night ? (
        <MoonShape offsetX={4} offsetY={-3} scale={0.78} />
      ) : (
        <SunShape cx={26} cy={14} r={5.6} rayInner={7.8} rayOuter={10.2} />
      )}
      <CloudShape fill="#f8fafc" stroke="#cbd5e1" dy={2} />
    </svg>
  );
}

function resolveLocalHour(hourObj) {
  if (hourObj?.time_iso) return getRomeHour(hourObj.time_iso);
  return hourObj?.hour ?? 12;
}

function resolveTimeLabel(hourObj) {
  if (hourObj?.time_iso) return formatTimeRome(hourObj.time_iso);
  return `${String(hourObj?.hour ?? 0).padStart(2, "0")}:00`;
}

export function WeatherForecastCard({
  title,
  targetDate,
  weather,
  rolling24h = false,
  selectedHour = null,
  selectedTimeIso = null,
  onSelectCoveredAlternative = null,
  style,
}) {
  if (!weather || !weather.available || !weather.hours?.length) {
    return null;
  }

  const temps = weather.hours.map((h) => Math.round(h.temperature_c) || 0);
  const minTemp = Math.min(...temps);
  const maxTemp = Math.max(...temps);
  const repHour = rolling24h
    ? weather.hours[0]
    : weather.hours.find((h) => {
        const localH = resolveLocalHour(h);
        return localH >= 12 && localH <= 15;
      }) || weather.hours[0];
  const repLocalHour = resolveLocalHour(repHour);
  const repDateRef = repHour?.time_iso || targetDate;

  return (
    <div
      className={`ios-weather-card ${weather.has_rain_risk ? "rainy" : ""}`}
      style={style}
    >
      <div className="ios-weather-header">
        <div>
          <div className="ios-weather-title">{title}</div>
          <div className="ios-weather-meta">
            {rolling24h ? "Prossime 24 ore" : targetDate} · {repHour.weather_label} · Min {minTemp}° / Max {maxTemp}°
          </div>
        </div>

        <div className="ios-weather-summary">
          {weather.has_rain_risk && (
            <span className="ios-weather-rain-pill">Pioggia prevista</span>
          )}
          <WeatherIcon
            code={repHour.weather_code}
            hour={repLocalHour}
            targetDate={repDateRef}
            size={52}
          />
        </div>
      </div>

      <div className="ios-weather-strip">
        {weather.hours.map((h, idx) => {
          const localHour = resolveLocalHour(h);
          const timeLabel = rolling24h && idx === 0 ? "Adesso" : resolveTimeLabel(h);
          const dateRef = h.time_iso || targetDate;
          const night = isNightHour(localHour, dateRef);
          const active = selectedTimeIso ? h.time_iso === selectedTimeIso : selectedHour === h.hour;
          const temp = Math.round(h.temperature_c) || 0;
          return (
            <div
              key={h.time_iso || `${idx}-${h.hour}`}
              className={`ios-weather-col ${night ? "night" : ""} ${active ? "active" : ""}`}
              title={`${h.weather_label} · Pioggia ${h.precipitation_probability}%`}
            >
              <div className="ios-weather-time">{timeLabel}</div>
              <WeatherIcon
                code={h.weather_code}
                hour={localHour}
                targetDate={dateRef}
                size={34}
              />
              <div
                className={`ios-weather-prob ${h.precipitation_probability > 0 ? "wet" : ""}`}
              >
                {h.precipitation_probability}%
              </div>
              <div className="ios-weather-temp">{temp}°</div>
            </div>
          );
        })}
      </div>

      {onSelectCoveredAlternative &&
        weather.has_rain_risk &&
        weather.covered_alternatives?.length > 0 && (
          <div className="ios-weather-alts">
            <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", marginBottom: "0.5rem" }}>
              <Umbrella size={16} />
              <strong>Rischio pioggia! Campi coperti disponibili:</strong>
            </div>
            <div className="pill-row">
              {weather.covered_alternatives.map((alt) => (
                <button
                  key={alt.pitch_config_id}
                  type="button"
                  className="btn btn-sm ios-weather-alt-btn"
                  onClick={() => onSelectCoveredAlternative(alt)}
                >
                  {alt.center_name} · {alt.label} (€{alt.price_per_hour}/h)
                </button>
              ))}
            </div>
          </div>
        )}
    </div>
  );
}

export function SlotWeatherBox({ hourWeather, targetDate, isCovered }) {
  if (!hourWeather) return null;

  const localHour = resolveLocalHour(hourWeather);
  const timeLabel = resolveTimeLabel(hourWeather);
  const night = isNightHour(localHour, targetDate);
  const temp = Math.round(hourWeather.temperature_c) || 0;

  return (
    <div
      className={`ios-slot-weather ${hourWeather.rain_risk ? "rain" : ""} ${night ? "night" : ""}`}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "0.75rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <WeatherIcon
            code={hourWeather.weather_code}
            hour={localHour}
            targetDate={targetDate}
            size={42}
          />
          <div>
            <div style={{ fontSize: "0.8rem", opacity: 0.9, fontWeight: 600 }}>
              Meteo alle {timeLabel}
            </div>
            <div style={{ fontSize: "1rem", fontWeight: 700 }}>
              {temp}°C · {hourWeather.weather_label} · Pioggia {hourWeather.precipitation_probability}%
            </div>
          </div>
        </div>

        <span
          className="badge"
          style={{
            background: "rgba(255, 255, 255, 0.2)",
            color: "#ffffff",
            borderColor: "rgba(255, 255, 255, 0.35)",
          }}
        >
          {isCovered ? "Campo Coperto" : "Campo Scoperto"}
        </span>
      </div>

      {hourWeather.rain_risk && !isCovered && (
        <div
          style={{
            fontSize: "0.84rem",
            marginTop: "0.6rem",
            padding: "0.45rem 0.65rem",
            borderRadius: "8px",
            background: "#fef3c7",
            color: "#92400e",
            fontWeight: 600,
          }}
        >
          Attenzione: rischio pioggia previsto in questa fascia su campo scoperto.
        </div>
      )}
    </div>
  );
}
