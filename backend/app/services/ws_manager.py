from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    """Hub WebSocket per aggiornamenti live del calendario, bacheca e notifiche utente."""

    def __init__(self) -> None:
        self.active_connections: set[WebSocket] = set()
        self.user_connections: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, websocket: WebSocket, user_id: int | None = None) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)
        if user_id is not None:
            self.user_connections[user_id].add(websocket)

    def disconnect(self, websocket: WebSocket, user_id: int | None = None) -> None:
        self.active_connections.discard(websocket)
        if user_id is not None and user_id in self.user_connections:
            self.user_connections[user_id].discard(websocket)
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]

    async def _safe_send(self, websocket: WebSocket, payload: dict[str, Any]) -> bool:
        try:
            await websocket.send_json(payload)
            return True
        except Exception:
            return False

    async def broadcast(self, event_type: str, data: dict[str, Any]) -> None:
        """Invia un evento globale a tutti i browser connessi (es. SLOT_UPDATED)."""
        payload = {"type": event_type, "data": data}
        dead: list[WebSocket] = []
        for ws in list(self.active_connections):
            if not await self._safe_send(ws, payload):
                dead.append(ws)
        for ws in dead:
            self._purge_socket(ws)

    async def send_to_user(self, user_id: int, event_type: str, data: dict[str, Any]) -> None:
        """Invia una notifica mirata a tutte le sessioni aperte di uno specifico utente."""
        sockets = list(self.user_connections.get(user_id, ()))
        if not sockets:
            return
        payload = {"type": event_type, "data": data}
        for ws in sockets:
            if not await self._safe_send(ws, payload):
                self._purge_socket(ws)

    def _purge_socket(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)
        empty_users: list[int] = []
        for uid, sockets in self.user_connections.items():
            sockets.discard(websocket)
            if not sockets:
                empty_users.append(uid)
        for uid in empty_users:
            del self.user_connections[uid]


ws_manager = ConnectionManager()
