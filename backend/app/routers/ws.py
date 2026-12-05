import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.security import ACCESS_COOKIE_NAME, decode_token
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["websocket"])


def _extract_user_id(token: str | None) -> int | None:
    if not token:
        return None
    try:
        payload = decode_token(token, expected_type="access")
        sub = payload.get("sub")
        return int(sub) if sub is not None else None
    except (jwt.PyJWTError, ValueError):
        return None


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str | None = Query(default=None, description="JWT opzionale per notifiche personali"),
):
    """Canale WebSocket persistente per calendario live, bacheca e campanella notifiche."""
    effective_token = token or websocket.cookies.get(ACCESS_COOKIE_NAME)
    user_id = _extract_user_id(effective_token)
    await ws_manager.connect(websocket, user_id=user_id)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, user_id=user_id)
    except Exception:
        ws_manager.disconnect(websocket, user_id=user_id)
