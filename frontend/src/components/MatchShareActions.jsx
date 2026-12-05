import { useEffect, useRef, useState } from "react";
import { Check, Copy, MessageCircle } from "lucide-react";
import {
  buildMatchInviteText,
  buildMatchShareUrl,
  buildWhatsAppShareUrl,
} from "../utils/share.js";

function fallbackCopyText(text) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(textarea);
  return ok;
}

export default function MatchShareActions({
  centerName,
  centerAddress = "",
  pitchLabel = "",
  pitchFormat,
  startTime,
  endTime,
  pricePerPlayer = null,
  totalPrice = null,
  bookingId = null,
  centerId = null,
  openLobby = false,
  missingPlayers = 0,
  neededPosition = "ANY",
  skillLevel = "ANY",
  notes = "",
  compact = false,
}) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  if (!startTime || !endTime || !centerName) return null;

  const matchUrl = buildMatchShareUrl({
    bookingId,
    centerId,
    startTime,
    openLobby,
  });

  const inviteText = buildMatchInviteText({
    centerName,
    centerAddress,
    pitchLabel,
    pitchFormat,
    startTime,
    endTime,
    pricePerPlayer,
    totalPrice,
    openLobby,
    missingPlayers,
    neededPosition,
    skillLevel,
    notes,
    matchUrl,
  });

  const whatsAppUrl = buildWhatsAppShareUrl(inviteText);

  const handleCopy = async () => {
    let success = false;
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(inviteText);
        success = true;
      } catch {
        success = fallbackCopyText(inviteText);
      }
    } else {
      success = fallbackCopyText(inviteText);
    }

    if (success) {
      setCopied(true);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setCopied(false), 2200);
    }
  };

  return (
    <div style={{ display: "inline-flex", gap: "0.45rem", flexWrap: "wrap", alignItems: "center" }}>
      <button type="button" className="btn btn-secondary btn-sm" onClick={handleCopy}>
        {copied ? <Check size={15} color="#16a34a" aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}
        <span>{copied ? "Invito copiato!" : "Copia invito"}</span>
      </button>
      <a
        href={whatsAppUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="btn btn-whatsapp btn-sm"
      >
        <MessageCircle size={15} aria-hidden="true" />
        <span>{compact ? "WhatsApp" : "Condividi su WhatsApp"}</span>
      </a>
    </div>
  );
}
