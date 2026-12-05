import { formatDateRangeRome, getRomeDateIso, parseUtcIso } from "./datetime.js";

const NEEDED_POSITION_LABELS = {
  PORTIERE: "Portiere",
  DIFENSORE: "Difensore",
  CENTROCAMPISTA: "Centrocampista",
  ATTACCANTE: "Attaccante",
  ANY: "Qualsiasi ruolo",
};

const SKILL_LEVEL_LABELS = {
  PRINCIPIANTE: "Principiante",
  INTERMEDIO: "Intermedio",
  COMPETITIVO: "Competitivo",
};

/**
 * Converte la durata tra due timestamp ISO in formato leggibile ("1h", "1h30", "2h").
 */
export function formatDurationLabel(startTime, endTime) {
  const start = parseUtcIso(startTime);
  const end = parseUtcIso(endTime);
  const diffMinutes = Math.round((end.getTime() - start.getTime()) / 60_000);
  if (!Number.isFinite(diffMinutes) || diffMinutes <= 0) return "";
  if (diffMinutes < 60) return `${diffMinutes} min`;
  const hours = Math.floor(diffMinutes / 60);
  const mins = diffMinutes % 60;
  return mins === 0 ? `${hours}h` : `${hours}h${String(mins).padStart(2, "0")}`;
}

/**
 * Costruisce il link diretto alla partita su PitchPulse (bacheca se aperta, centro altrimenti).
 */
export function buildMatchShareUrl({ bookingId = null, centerId = null, startTime = null, openLobby = false }) {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  if (openLobby && bookingId) {
    return `${origin}/lobby?match=${bookingId}`;
  }
  if (centerId) {
    const dateParam = startTime ? `?date=${getRomeDateIso(startTime)}` : "";
    return `${origin}/centers/${centerId}${dateParam}`;
  }
  return `${origin}/bookings`;
}

/**
 * Genera il testo pronto per WhatsApp o copia negli appunti con dettagli partita in ora italiana.
 */
export function buildMatchInviteText({
  centerName,
  centerAddress = "",
  pitchLabel = "",
  pitchFormat,
  startTime,
  endTime,
  pricePerPlayer = null,
  totalPrice = null,
  openLobby = false,
  missingPlayers = 0,
  neededPosition = "ANY",
  skillLevel = "ANY",
  notes = "",
  matchUrl = "",
}) {
  const whenRange = formatDateRangeRome(startTime, endTime);
  const durationLabel = formatDurationLabel(startTime, endTime);

  let perPlayerShare = null;
  if (pricePerPlayer !== null && pricePerPlayer !== undefined && Number(pricePerPlayer) > 0) {
    perPlayerShare = Number(pricePerPlayer);
  } else if (Number(totalPrice) > 0 && Number(pitchFormat) > 0) {
    perPlayerShare = Number(totalPrice) / (Number(pitchFormat) * 2);
  }

  const lines = [
    `⚽ Partita Calcio a ${pitchFormat} — ${centerName}`,
    ...(centerAddress ? [`📍 ${centerAddress}`] : []),
    `🕒 ${whenRange}${durationLabel ? ` (${durationLabel})` : ""}`,
    ...(pitchLabel ? [`🏟️ ${pitchLabel}`] : []),
    ...(skillLevel && SKILL_LEVEL_LABELS[skillLevel]
      ? [`🏅 Livello: ${SKILL_LEVEL_LABELS[skillLevel]}`]
      : []),
    ...(perPlayerShare !== null ? [`💶 Quota stimata: €${perPlayerShare.toFixed(2)} a testa`] : []),
  ];

  if (openLobby && Number(missingPlayers) > 0) {
    const roleLabel = NEEDED_POSITION_LABELS[neededPosition] || neededPosition;
    const roleSuffix = neededPosition && neededPosition !== "ANY" ? ` (ruolo: ${roleLabel})` : "";
    lines.push(
      `🙋 Cercasi ${missingPlayers} giocator${Number(missingPlayers) === 1 ? "e" : "i"}${roleSuffix}`
    );
  }

  if (notes && notes.trim()) {
    lines.push(`📝 ${notes.trim()}`);
  }
  if (matchUrl) {
    lines.push(`🔗 ${matchUrl}`);
  }

  return lines.join("\n");
}

/**
 * Costruisce il URL ufficiale di condivisione WhatsApp con testo precompilato.
 */
export function buildWhatsAppShareUrl(inviteText) {
  return `https://wa.me/?text=${encodeURIComponent(inviteText)}`;
}
