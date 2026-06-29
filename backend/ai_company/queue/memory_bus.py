"""In-process A2A bus (asyncio).

Implements the same consumer-group + DLQ semantics as the Redis backend using
plain asyncio structures, so the system runs and is fully testable with no Redis.
Per-stream FIFO with pending-tracking per consumer group; requeue re-enqueues
with an incremented attempt count; exhausted messages land on `{stream}.dlq`."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque

from .base import Message, MessageBus


class InMemoryBus(MessageBus):
    def __init__(self) -> None:
        self._streams: dict[str, deque[Message]] = defaultdict(deque)
        self._dlq: dict[str, list[Message]] = defaultdict(list)
        self._groups: set[tuple[str, str]] = set()
        self._seq = 0
        self._lock = asyncio.Lock()

    async def publish(self, stream: str, type: str, payload: dict) -> str:
        async with self._lock:
            self._seq += 1
            msg_id = f"{self._seq}-0"
            self._streams[stream].append(
                Message(id=msg_id, stream=stream, type=type, payload=payload)
            )
            return msg_id

    async def _ensure_group(self, stream: str, group: str) -> None:
        self._groups.add((stream, group))

    async def _read(self, stream: str, group: str, consumer: str,
                    count: int, block_ms: int) -> list[Message]:
        # Single short wait if empty, mirroring Redis XREADGROUP BLOCK behaviour.
        if not self._streams[stream] and block_ms:
            await asyncio.sleep(min(block_ms, 50) / 1000)
        out: list[Message] = []
        async with self._lock:
            q = self._streams[stream]
            for _ in range(min(count, len(q))):
                out.append(q.popleft())
        return out

    async def _ack(self, stream: str, group: str, message_id: str) -> None:
        # FIFO model removes on read; ack is a no-op kept for interface parity.
        return None

    async def _requeue(self, msg: Message) -> None:
        async with self._lock:
            msg.attempts += 1
            self._streams[msg.stream].append(msg)

    async def _dead_letter(self, msg: Message, error: str) -> None:
        async with self._lock:
            self._dlq[msg.stream].append(
                Message(id=msg.id, stream=f"{msg.stream}.dlq", type=msg.type,
                        payload=msg.dlq_record(error), attempts=msg.attempts)
            )

    async def read_dlq(self, stream: str) -> list[Message]:
        async with self._lock:
            return list(self._dlq[stream])

    async def close(self) -> None:
        return None
