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
    let activeWs = null;
    let reconnectTimer = null;
    let pingTimer = null;
    let isDisposed = false;

    const connect = () => {
      if (isDisposed) return;
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const query = token ? `?token=${encodeURIComponent(token)}` : "";
      const url = `${protocol}//${window.location.host}/ws${query}`;

      setWsStatus("connecting");
      const socket = new WebSocket(url);
      activeWs = socket;

      socket.onopen = () => {
        if (isDisposed || activeWs !== socket) return;
        setWsStatus("connected");
        pingTimer = setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send("ping");
          }
        }, 25000);
      };

      socket.onmessage = (event) => {
        if (isDisposed || activeWs !== socket) return;
        if (event.data === "pong") return;
        try {
          const parsed = JSON.parse(event.data);
          setLastEvent({ ...parsed, ts: Date.now() });

          if (parsed.type === "NOTIFICATION" && parsed.data) {
            const incoming = parsed.data;
            setNotifications((prev) => {
              if (incoming.id !== undefined && prev.some((n) => n.id === incoming.id)) {
                return prev;
              }
              setUnreadCount((count) => count + 1);
              return [incoming, ...prev].slice(0, 50);
            });
            showToast(incoming.message);
          }
        } catch {
          // Ignora frame testuali non JSON
        }
      };

      socket.onclose = () => {
        if (pingTimer) clearInterval(pingTimer);
        if (isDisposed || activeWs !== socket) return;
        setWsStatus("disconnected");
        reconnectTimer = setTimeout(connect, 3000);
      };

      socket.onerror = () => {
        if (activeWs === socket) {
          socket.close();
        }
      };
    };

    connect();

    return () => {
      isDisposed = true;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (activeWs) activeWs.close();
    };
  }, [token, showToast]);

  const markRead = async (id) => {
    const target = notifications.find((n) => n.id === id);
    if (!target || target.is_read) return;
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
