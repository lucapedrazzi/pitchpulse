import { CalendarPlus } from "lucide-react";
import { buildGoogleCalendarUrl } from "../utils/calendar.js";

export default function GoogleCalendarButton({
  title,
  startTime,
  endTime,
  location = "",
  description = "",
  label = "Aggiungi a Google Calendar",
  className = "btn btn-secondary btn-sm",
}) {
  if (!startTime || !endTime) return null;

  const url = buildGoogleCalendarUrl({
    title,
    startTime,
    endTime,
    location,
    description,
  });

  if (!url) return null;

  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={className}
    >
      <CalendarPlus size={16} aria-hidden="true" />
      <span>{label}</span>
    </a>
  );
}
