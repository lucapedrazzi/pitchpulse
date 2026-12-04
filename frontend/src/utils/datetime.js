export const APP_TIMEZONE = "Europe/Rome";

/**
 * Converte una stringa ISO (anche senza suffisso "Z" come quelle di Open-Meteo in UTC)
 * in un oggetto Date interpretandola sempre come UTC.
 */
export function parseUtcIso(iso) {
  if (!iso) return new Date(NaN);
  if (iso instanceof Date) return iso;
  const s = String(iso).trim();
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(s);
  return new Date(hasTz ? s : `${s}Z`);
}

/** Formatta l'ora locale italiana (es. "21:00"). */
export function formatTimeRome(iso) {
  return parseUtcIso(iso).toLocaleTimeString("it-IT", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: APP_TIMEZONE,
  });
}

/** Formatta data e ora locale italiana (es. "04/12, 21:00" oppure "04/12/2026, 21:00"). */
export function formatDateTimeRome(iso, includeYear = false) {
  return parseUtcIso(iso).toLocaleString("it-IT", {
    day: "2-digit",
    month: "2-digit",
    ...(includeYear ? { year: "numeric" } : {}),
    hour: "2-digit",
    minute: "2-digit",
    timeZone: APP_TIMEZONE,
  });
}

/** Formatta data e intervallo orario locale italiano (es. "04/12/2026 · 21:00–22:00"). */
export function formatDateRangeRome(startIso, endIso) {
  const start = parseUtcIso(startIso);
  const datePart = start.toLocaleDateString("it-IT", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: APP_TIMEZONE,
  });
  return `${datePart} · ${formatTimeRome(startIso)}–${formatTimeRome(endIso)}`;
}

/** Restituisce l'ora intera (0..23) in Europe/Rome per distinguere giorno e notte. */
export function getRomeHour(iso) {
  const formatted = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    hour12: false,
    timeZone: APP_TIMEZONE,
  }).format(parseUtcIso(iso));
  const parsed = Number(formatted);
  return parsed === 24 ? 0 : parsed;
}

/** Restituisce la data ISO locale italiana (YYYY-MM-DD). */
export function getRomeDateIso(iso) {
  return new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: APP_TIMEZONE,
  }).format(parseUtcIso(iso));
}
