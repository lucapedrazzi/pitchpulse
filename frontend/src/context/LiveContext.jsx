import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { notificationsApi } from "../api/client.js";
import { useAuth } from "./AuthContext.jsx";

const LiveContext = createContext(null);

export function LiveProvider({ children }) {
  const { user, token } = useAuth();
  const [wsStatus, setWsStatus] = useState("connecting");
  const [lastEvent, setLastEvent] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  const refreshNotifications = useCallback(async () => {
    if (!token) {
      setNotifications([]);
      setUnreadCount(0);
      return;
    }
    try {
      const data = await notificationsApi.list();
      setNotifications(data.items || []);
      setUnreadCount(data.unread_count || 0);
    } catch {
      // Ignora errori transitori se il token è appena cambiato
    }
  }, [token]);

  useEffect(() => {
    refreshNotifications();
  }, [refreshNotifications, user?.id]);

  const showToast = useCallback((message) => {
    setToast(message);
    if (toastTimerRef.current) {
      clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = setTimeout(() => {
      setToast(null);
    }, 5000);
  }, []);

  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);

  // Connessione WebSocket persistente con riconnessione automatica e keepalive ping
  useEffect(() => {
    let ws = null;
    let reconnectTimer = null;
    let pingTimer = null;
    let isDisposed = false;

    const connect = () => {
      if (isDisposed) return;
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const query = token ? `?token=${encodeURIComponent(token)}` : "";
      const url = `${protocol}//${window.location.host}/ws${query}`;

      setWsStatus("connecting");
      ws = new WebSocket(url);

      ws.onopen = () => {
        setWsStatus("connected");
        pingTimer = setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 25000);
      };

      ws.onmessage = (event) => {
        if (event.data === "pong") return;
        try {
          const parsed = JSON.parse(event.data);
          setLastEvent({ ...parsed, ts: Date.now() });

          if (parsed.type === "NOTIFICATION" && parsed.data) {
            setNotifications((prev) => [parsed.data, ...prev].slice(0, 50));
            setUnreadCount((prev) => prev + 1);
            showToast(parsed.data.message);
          }
        } catch {
          // Ignora frame testuali non JSON
        }
      };

      ws.onclose = () => {
        setWsStatus("disconnected");
        if (pingTimer) clearInterval(pingTimer);
        if (!isDisposed) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      isDisposed = true;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [token, showToast]);

  const markRead = async (id) => {
    await notificationsApi.markRead(id);
    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
    );
    setUnreadCount((prev) => Math.max(0, prev - 1));
  };

  const markAllRead = async () => {
    await notificationsApi.markAllRead();
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    setUnreadCount(0);
  };

  return (
    <LiveContext.Provider
      value={{
        wsStatus,
        lastEvent,
        notifications,
        unreadCount,
        toast,
        dismissToast,
        refreshNotifications,
        markRead,
        markAllRead,
      }}
    >
      {children}
    </LiveContext.Provider>
  );
}

export function useLive() {
  const ctx = useContext(LiveContext);
  if (!ctx) {
    throw new Error("useLive deve essere usato dentro LiveProvider");
  }
  return ctx;
}
