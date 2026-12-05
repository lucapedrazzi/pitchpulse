import { APP_TIMEZONE, parseUtcIso } from "./datetime.js";

function formatGoogleCalendarUtc(iso) {
  const date = parseUtcIso(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getUTCFullYear()}` +
    `${pad(date.getUTCMonth() + 1)}` +
    `${pad(date.getUTCDate())}T` +
    `${pad(date.getUTCHours())}` +
    `${pad(date.getUTCMinutes())}` +
    `${pad(date.getUTCSeconds())}Z`
  );
}

/**
 * Costruisce un link "Aggiungi a Google Calendar" (action=TEMPLATE)
 * formattando startTime/endTime in UTC (YYYYMMDDTHHMMSSZ/YYYYMMDDTHHMMSSZ)
 * con fuso orario Europe/Rome.
 */
export function buildGoogleCalendarUrl({
  title,
  startTime,
  endTime,
  location = "",
  description = "",
}) {
  const startFmt = formatGoogleCalendarUtc(startTime);
  const endFmt = formatGoogleCalendarUtc(endTime);
  if (!startFmt || !endFmt) return "";

  const params = new URLSearchParams({
    action: "TEMPLATE",
    text: title || "",
    dates: `${startFmt}/${endFmt}`,
    ctz: APP_TIMEZONE,
  });

  if (location && location.trim()) {
    params.set("location", location.trim());
  }
  if (description && description.trim()) {
    params.set("details", description.trim());
  }

  return `https://calendar.google.com/calendar/render?${params.toString()}`;
}
