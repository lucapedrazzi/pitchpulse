import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Bell,
  Building2,
  CalendarCheck,
  ClipboardList,
  LogIn,
  LogOut,
  Map as MapIcon,
  ShieldCheck,
  User as UserIcon,
  Users,
  Wrench,
} from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import { useLive } from "../context/LiveContext.jsx";
import { formatDateTimeRome } from "../utils/datetime.js";

const ROLE_LABELS = {
  PLAYER: "Giocatore",
  CENTER_MANAGER: "Gestore Centro",
  PLATFORM_ADMIN: "Admin Rete",
};

export default function Navbar() {
  const { user, logout } = useAuth();
  const { wsStatus, notifications, unreadCount, markRead, markAllRead } = useLive();
  const [openBell, setOpenBell] = useState(false);
  const navigate = useNavigate();

  const isManager = user && (user.role === "CENTER_MANAGER" || user.role === "PLATFORM_ADMIN");
  const isAdmin = user && user.role === "PLATFORM_ADMIN";

  const handleLogout = async () => {
    setOpenBell(false);
    await logout();
    navigate("/");
  };

  return (
    <header className="navbar">
      <div className="brand-group">
        <NavLink to="/" className="brand-logo">
          <span>⚽</span>
          <span>PitchPulse</span>
        </NavLink>
        <span className="ws-pill" title="Stato connessione WebSocket in tempo reale">
          <span className={`ws-dot ${wsStatus === "connected" ? "online" : "offline"}`} />
          {wsStatus === "connected" ? "Live" : "Riconnessione..."}
        </span>
      </div>

      <nav className="nav-links">
        <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
          <CalendarCheck size={16} />
          Prenota
        </NavLink>
        <NavLink
          to="/map"
          className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
        >
          <MapIcon size={16} />
          Mappa
        </NavLink>
        <NavLink
          to="/bookings"
          className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
        >
          <ClipboardList size={16} />
          Le mie prenotazioni
        </NavLink>
        <NavLink
          to="/lobby"
          className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
        >
          <Users size={16} />
          Manca il Decimo
        </NavLink>
        <NavLink
          to="/maintenance"
          className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
        >
          <Wrench size={16} />
          Guasti
        </NavLink>
        {isManager && (
          <NavLink
            to="/manager"
            className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
          >
            <Building2 size={16} />
            Gestore
          </NavLink>
        )}
        {isAdmin && (
          <NavLink
            to="/admin"
            className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
          >
            <ShieldCheck size={16} />
            Admin
          </NavLink>
        )}
      </nav>

      <div className="nav-actions">
        {user ? (
          <>
            <button
              type="button"
              className="btn btn-secondary btn-sm notif-btn"
              onClick={() => setOpenBell((prev) => !prev)}
              aria-label="Notifiche"
            >
              <Bell size={16} />
              {unreadCount > 0 && <span className="notif-count">{unreadCount}</span>}
            </button>

            {openBell && (
              <div className="notif-dropdown">
                <div className="card-header" style={{ marginBottom: "0.5rem" }}>
                  <strong>Notifiche ({unreadCount} nuove)</strong>
                  {unreadCount > 0 && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={markAllRead}
                    >
                      Segna tutte lette
                    </button>
                  )}
                </div>
                {notifications.length === 0 ? (
                  <p style={{ color: "var(--muted)", fontSize: "0.85rem" }}>
                    Nessuna notifica presente.
                  </p>
                ) : (
                  notifications.map((n) => (
                    <div
                      key={n.id}
                      className={`notif-item ${n.is_read ? "" : "unread"}`}
                      onClick={() => !n.is_read && markRead(n.id)}
                    >
                      <div>{n.message}</div>
                      <div style={{ fontSize: "0.72rem", color: "var(--muted)", marginTop: "4px" }}>
                        {formatDateTimeRome(n.created_at, true)}
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            <NavLink
              to="/profile"
              className={({ isActive }) => `profile-pill ${isActive ? "active" : ""}`}
              title={`Personalizza profilo (${user.email})`}
            >
              <UserIcon size={14} />
              <span>
                {user.full_name.split(" ")[0]} · {ROLE_LABELS[user.role] || user.role}
              </span>
            </NavLink>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
              <LogOut size={15} />
              Esci
            </button>
          </>
        ) : (
          <NavLink to="/auth" className="btn btn-primary btn-sm">
            <LogIn size={15} />
            Accedi
          </NavLink>
        )}
      </div>
    </header>
  );
}
