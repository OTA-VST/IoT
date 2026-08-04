"""WebSocket connection manager — broadcasts inspection events to all connected clients."""
import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._active: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._active.append(websocket)
        logger.info("WS client connected; total=%d", len(self._active))

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            if websocket in self._active:
                self._active.remove(websocket)
        logger.info("WS client disconnected; total=%d", len(self._active))

    async def broadcast(self, data: dict[str, Any]) -> None:
        """Send a JSON payload to every connected client; silently drops dead connections."""
        payload = json.dumps(data, default=str)
        dead: list[WebSocket] = []
        async with self._lock:
            targets = list(self._active)
        for ws in targets:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    if ws in self._active:
                        self._active.remove(ws)


manager = ConnectionManager()
