import { Component } from "react";

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: "" };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || "",
    };
  }

  componentDidCatch(error, errorInfo) {
    console.error("PitchPulse UI ErrorBoundary:", error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          style={{
            minHeight: "100vh",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: "1.5rem",
            background: "var(--surface-2, #f0f7ff)",
            color: "var(--text, #0f172a)",
          }}
        >
          <div
            className="card"
            style={{
              maxWidth: "480px",
              width: "100%",
              padding: "2rem",
              background: "var(--surface, #ffffff)",
              border: "1px solid var(--border, #d6e6ff)",
              borderRadius: "16px",
              textAlign: "center",
              boxShadow: "0 12px 32px rgba(15, 23, 42, 0.08)",
            }}
          >
            <div style={{ fontSize: "2.25rem", marginBottom: "0.75rem" }}>⚽</div>
            <h1 style={{ fontSize: "1.35rem", fontWeight: 700, marginBottom: "0.5rem" }}>
              Qualcosa è andato storto
            </h1>
            <p
              style={{
                color: "var(--muted, #475569)",
                fontSize: "0.95rem",
                marginBottom: "1.25rem",
              }}
            >
              Si è verificato un errore imprevisto nella schermata.
            </p>
            {this.state.errorMessage && (
              <p
                style={{
                  fontSize: "0.82rem",
                  color: "var(--muted, #475569)",
                  background: "var(--surface-2, #f0f7ff)",
                  border: "1px solid var(--border, #d6e6ff)",
                  borderRadius: "10px",
                  padding: "0.65rem 0.85rem",
                  marginBottom: "1.25rem",
                  wordBreak: "break-word",
                }}
              >
                {this.state.errorMessage}
              </p>
            )}
            <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => window.location.reload()}
              >
                Ricarica la pagina
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => window.location.assign("/")}
              >
                Torna alla Home
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
