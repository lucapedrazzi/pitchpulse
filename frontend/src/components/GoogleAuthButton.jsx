import { useEffect, useRef, useState } from "react";
import { authApi } from "../api/client.js";

const GIS_SCRIPT_ID = "google-identity-services-script";
const GIS_SCRIPT_SRC = "https://accounts.google.com/gsi/client";

function GoogleLogoSvg() {
  return (
    <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.45a5.52 5.52 0 0 1-2.39 3.62v3h3.87c2.26-2.08 3.56-5.15 3.56-8.65Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3a7.17 7.17 0 0 1-10.67-3.77H1.4v3.09A12 12 0 0 0 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.39 14.32a7.2 7.2 0 0 1 0-4.64V6.59H1.4a12 12 0 0 0 0 10.82l3.99-3.09Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.4 6.59l3.99 3.09A7.16 7.16 0 0 1 12 4.75Z"
      />
    </svg>
  );
}

/**
 * Pulsante Google Sign-In (OAuth 2.0 / Google Identity Services).
 * - Se GOOGLE_CLIENT_ID è configurato (da /api/auth/google/config o VITE_GOOGLE_CLIENT_ID),
 *   carica lo script ufficiale Google Identity Services e restituisce il JWT `credential` al callback.
 * - Altrimenti mostra il pulsante Google pronto all'uso con guida chiara alla configurazione.
 */
export default function GoogleAuthButton({ mode = "login", disabled = false, onCredential }) {
  const wrapperRef = useRef(null);
  const containerRef = useRef(null);
  const callbackRef = useRef(onCredential);
  callbackRef.current = onCredential;

  const [clientId, setClientId] = useState(
    () => (import.meta.env.VITE_GOOGLE_CLIENT_ID || "").trim()
  );
  const [configLoaded, setConfigLoaded] = useState(Boolean(clientId));
  const [gsiReady, setGsiReady] = useState(false);
  const [gsiFailed, setGsiFailed] = useState(false);
  const [setupHint, setSetupHint] = useState(false);

  useEffect(() => {
    if (clientId) {
      setConfigLoaded(true);
      return;
    }
    let active = true;
    authApi
      .googleConfig()
      .then((cfg) => {
        if (active && cfg?.enabled && cfg.client_id) {
          setClientId(cfg.client_id);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setConfigLoaded(true);
      });
    return () => {
      active = false;
    };
  }, [clientId]);

  useEffect(() => {
    if (!clientId) return;

    setGsiFailed(false);
    setGsiReady(false);
    let fallbackTimer = null;
    let resizeTimer = null;
    let resizeObserver = null;
    let lastWidth = 0;

    const getTargetWidth = () => {
      const measured = wrapperRef.current?.getBoundingClientRect().width || 320;
      return Math.max(200, Math.min(400, Math.floor(measured)));
    };

    const getRenderedHeight = (container) => {
      if (!container) return 0;
      const btnEl = container.querySelector('[role="button"]');
      const iframe = container.querySelector("iframe");
      return Math.max(
        container.getBoundingClientRect().height,
        btnEl ? btnEl.getBoundingClientRect().height : 0,
        iframe ? iframe.getBoundingClientRect().height : 0
      );
    };

    const verifyGsiRendered = () => {
      const height = getRenderedHeight(containerRef.current);
      setGsiFailed(height < 20);
    };

    const renderGsiButton = () => {
      if (!window.google?.accounts?.id || !containerRef.current) return;
      const targetWidth = getTargetWidth();
      lastWidth = targetWidth;
      containerRef.current.innerHTML = "";
      window.google.accounts.id.renderButton(containerRef.current, {
        theme: "outline",
        size: "large",
        shape: "pill",
        width: targetWidth,
        locale: "it",
        text: mode === "register" ? "signup_with" : "continue_with",
      });
    };

    const handleResize = () => {
      if (resizeTimer) window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(() => {
        const nextWidth = getTargetWidth();
        if (Math.abs(nextWidth - lastWidth) >= 8) {
          renderGsiButton();
        }
      }, 150);
    };

    const initGsi = () => {
      if (!window.google?.accounts?.id || !containerRef.current) return;
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: (response) => {
          if (response?.credential && callbackRef.current) {
            callbackRef.current(response.credential);
          }
        },
      });
      renderGsiButton();
      setGsiReady(true);

      // Se Google risponde 403 sull'iframe /gsi/button (origine non autorizzata in Cloud Console),
      // né il pulsante né l'iframe hanno altezza utile: attiviamo il fallback diagnostico.
      if (typeof ResizeObserver !== "undefined") {
        resizeObserver = new ResizeObserver(() => {
          if (getRenderedHeight(containerRef.current) >= 20) {
            setGsiFailed(false);
          }
        });
        resizeObserver.observe(containerRef.current);
      }
      window.addEventListener("resize", handleResize);
      fallbackTimer = window.setTimeout(verifyGsiRendered, 1200);
    };

    const onScriptError = () => {
      setGsiReady(false);
      setGsiFailed(true);
    };

    if (window.google?.accounts?.id) {
      initGsi();
      return () => {
        window.removeEventListener("resize", handleResize);
        if (fallbackTimer) window.clearTimeout(fallbackTimer);
        if (resizeTimer) window.clearTimeout(resizeTimer);
        if (resizeObserver) resizeObserver.disconnect();
      };
    }

    let script = document.getElementById(GIS_SCRIPT_ID);
    if (!script) {
      script = document.createElement("script");
      script.id = GIS_SCRIPT_ID;
      script.src = GIS_SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    script.addEventListener("load", initGsi);
    script.addEventListener("error", onScriptError);
    return () => {
      script.removeEventListener("load", initGsi);
      script.removeEventListener("error", onScriptError);
      window.removeEventListener("resize", handleResize);
      if (fallbackTimer) window.clearTimeout(fallbackTimer);
      if (resizeTimer) window.clearTimeout(resizeTimer);
      if (resizeObserver) resizeObserver.disconnect();
    };
  }, [clientId, mode]);

  const label = mode === "register" ? "Registrati con Google" : "Continua con Google";

  return (
    <div style={{ marginTop: "0.95rem" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "0.75rem",
          marginBottom: "0.9rem",
          color: "var(--muted)",
          fontSize: "0.82rem",
          fontWeight: 600,
        }}
      >
        <div style={{ flex: 1, height: "1px", background: "var(--border)" }} />
        <span>oppure</span>
        <div style={{ flex: 1, height: "1px", background: "var(--border)" }} />
      </div>

      {clientId && (
        <div
          ref={wrapperRef}
          style={{
            width: "100%",
            maxWidth: "100%",
            overflow: "hidden",
            display: gsiFailed ? "none" : "flex",
            flexDirection: "column",
            alignItems: "center",
            minHeight: "44px",
            opacity: disabled ? 0.55 : 1,
            pointerEvents: disabled ? "none" : "auto",
          }}
        >
          <div ref={containerRef} style={{ maxWidth: "100%" }} />
          {!gsiReady && (
            <button type="button" className="btn btn-secondary" style={{ width: "100%" }} disabled>
              <GoogleLogoSvg />
              Caricamento Google...
            </button>
          )}
        </div>
      )}

      {(!clientId || gsiFailed) && (
        <>
          <button
            type="button"
            className="btn btn-secondary"
            style={{
              width: "100%",
              background: "#ffffff",
              color: "#0f172a",
              borderColor: "#cbd5e1",
              boxShadow: "0 2px 8px rgba(15, 23, 42, 0.05)",
            }}
            disabled={disabled || !configLoaded}
            onClick={() => setSetupHint((prev) => !prev)}
          >
            <GoogleLogoSvg />
            <span>{label}</span>
          </button>

          {(setupHint || gsiFailed) && (
            <div className="alert alert-info" style={{ marginTop: "0.65rem", marginBottom: 0 }}>
              {gsiFailed ? (
                <>
                  <strong>Accesso Google non disponibile su questa origine:</strong> il widget
                  Google Identity Services non si è caricato (HTTP 403/blocco origine). Verifica in
                  Google Cloud Console → Credenziali OAuth 2.0 che{" "}
                  <code>http://localhost:5173</code> e <code>http://localhost</code> siano tra le{" "}
                  <em>Origini JavaScript autorizzate</em> per il <code>GOOGLE_CLIENT_ID</code>{" "}
                  configurato.
                </>
              ) : (
                <>
                  <strong>Configurazione Google OAuth:</strong> per attivare l&apos;accesso reale
                  con il tuo account Google, inserisci <code>GOOGLE_CLIENT_ID</code> in{" "}
                  <code>backend/.env</code> (da Google Cloud Console → Credenziali OAuth 2.0,
                  origine autorizzata <code>http://localhost:5173</code>) e riavvia il backend.
                </>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
