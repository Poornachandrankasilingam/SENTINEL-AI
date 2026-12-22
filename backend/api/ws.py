"""Authenticated WebSocket connection manager for live dashboard updates."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from backend.security.auth import decode_access_token, get_active_ipc_token

router = APIRouter(tags=["websocket"])


class WebSocketManager:
    """Broadcasts live telemetry, threat, and approval events to authenticated UI clients."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def broadcast(self, event_type: str, payload: dict[str, Any]) -> None:
        if not self._connections:
            return
        message = json.dumps({"type": event_type, "payload": payload}, default=str)
        stale: list[WebSocket] = []
        for conn in list(self._connections):
            try:
                await conn.send_text(message)
            except Exception:
                stale.append(conn)
        for conn in stale:
            self.disconnect(conn)

    @property
    def active_count(self) -> int:
        return len(self._connections)


ws_manager = WebSocketManager()


@router.websocket("/ws/events")
async def events_websocket(websocket: WebSocket) -> None:
    """Authenticate via query/header tokens and stream real-time security updates."""
    expected_ipc = get_active_ipc_token()
    provided_ipc = websocket.headers.get("x-sentinel-token") or websocket.query_params.get("ipc_token")
    if expected_ipc is not None:
        if not provided_ipc or not hmac.compare_digest(provided_ipc, expected_ipc):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

    bearer = websocket.headers.get("authorization", "")
    token = bearer.removeprefix("Bearer ").strip() if bearer.lower().startswith("bearer ") else None
    token = token or websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        decode_access_token(token)
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws_manager.connect(websocket)
    try:
        await websocket.send_json({"type": "connection.established", "payload": {"status": "connected"}})
        while True:
            raw = await websocket.receive_text()
            if raw == "ping":
                await websocket.send_json({"type": "pong", "payload": {}})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
