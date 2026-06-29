"""WebSocket hub broadcasting the live company activity feed.

Agents emit (agent, message) events through RunContext; the API wires that to
hub.broadcast so every connected dashboard sees the company working in real time."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from ..observability.logging import get_logger

log = get_logger(__name__)


@dataclass
class FeedHub:
    _clients: set = field(default_factory=set)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def connect(self, ws) -> None:
        async with self._lock:
            self._clients.add(ws)

    async def disconnect(self, ws) -> None:
        async with self._lock:
            self._clients.discard(ws)

    def make_emitter(self, project_id: int | None = None):
        async def emit(agent: str, message: str) -> None:
            await self.broadcast({"project_id": project_id, "agent": agent, "message": message})
        return emit

    async def broadcast(self, event: dict) -> None:
        async with self._lock:
            clients = list(self._clients)
        for ws in clients:
            try:
                await ws.send_json(event)
            except Exception:
                await self.disconnect(ws)


hub = FeedHub()
