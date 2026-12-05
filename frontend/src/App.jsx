import { Navigate, Route, Routes } from "react-router-dom";
import Navbar from "./components/Navbar.jsx";
import { useLive } from "./context/LiveContext.jsx";
import AdminPage from "./pages/AdminPage.jsx";
import AuthPage from "./pages/AuthPage.jsx";
import CenterBookingPage from "./pages/CenterBookingPage.jsx";
import ExplorePage from "./pages/ExplorePage.jsx";
import LobbyPage from "./pages/LobbyPage.jsx";
import MaintenancePage from "./pages/MaintenancePage.jsx";
import ManagerDashboard from "./pages/ManagerDashboard.jsx";
import MapPage from "./pages/MapPage.jsx";
import MyBookingsPage from "./pages/MyBookingsPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";

export default function App() {
  const { toast, dismissToast } = useLive();

  return (
    <div className="app-shell">
      <Navbar />

      <Routes>
        <Route path="/" element={<ExplorePage />} />
        <Route path="/map" element={<MapPage />} />
        <Route path="/bookings" element={<MyBookingsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/centers/:centerId" element={<CenterBookingPage />} />
        <Route path="/lobby" element={<LobbyPage />} />
        <Route path="/maintenance" element={<MaintenancePage />} />
        <Route path="/manager" element={<ManagerDashboard />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/auth" element={<AuthPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>

      {toast && (
        <div className="toast" role="status">
          <div>
            <div style={{ fontWeight: 700, fontSize: "0.82rem", color: "var(--primary)" }}>
              Notifica Live
            </div>
            <div style={{ fontSize: "0.86rem" }}>{toast}</div>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={dismissToast}
          >
            OK
          </button>
        </div>
      )}
    </div>
  );
}
