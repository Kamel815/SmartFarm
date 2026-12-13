"""WebSocket connection manager for real-time robot and dashboard updates."""

from collections import defaultdict
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages per-user and per-robot WebSocket channels."""

    def __init__(self) -> None:
        self._user_connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._robot_connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect_user(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._user_connections[user_id].add(websocket)

    async def disconnect_user(self, user_id: int, websocket: WebSocket) -> None:
        self._user_connections[user_id].discard(websocket)
        if not self._user_connections[user_id]:
            self._user_connections.pop(user_id, None)

    async def connect_robot(self, robot_key: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._robot_connections[robot_key].add(websocket)

    async def disconnect_robot(self, robot_key: str, websocket: WebSocket) -> None:
        self._robot_connections[robot_key].discard(websocket)
        if not self._robot_connections[robot_key]:
            self._robot_connections.pop(robot_key, None)

    async def send_to_user(self, user_id: int, event: str, data: dict[str, Any]) -> None:
        payload = {"event": event, "data": data}
        dead: list[WebSocket] = []
        for ws in list(self._user_connections.get(user_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect_user(user_id, ws)

    async def send_to_robot_channel(
        self,
        robot_id: int,
        robot_code: str,
        user_id: int,
        event: str,
        data: dict[str, Any],
    ) -> None:
        payload = {"event": event, "data": data}
        for key in {str(robot_id), robot_code}:
            dead: list[WebSocket] = []
            for ws in list(self._robot_connections.get(key, ())):
                try:
                    await ws.send_json(payload)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                await self.disconnect_robot(key, ws)
        await self.send_to_user(user_id, event, data)


ws_manager = WebSocketManager()
