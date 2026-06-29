"""Agent-to-agent (A2A) message bus interface.

A durable, at-least-once message bus with consumer groups, retries, and a
dead-letter queue (DLQ). Two backends implement the same contract:

- RedisStreamsBus  — production (Redis Streams + consumer groups)
- InMemoryBus      — dev/test (asyncio, zero dependencies)

Agents publish work onto named streams; worker pools consume with `process`,
which acks on success and retries on failure, dead-lettering after
`max_attempts`. This decouples agents so a slow or failing consumer can't block
producers, and no message is lost on a transient error."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..observability.logging import get_logger

log = get_logger(__name__)


@dataclass
class Message:
    id: str
    stream: str
    type: str
    payload: dict
    attempts: int = 1  # delivery count (1 on first receipt)

    def dlq_record(self, error: str) -> dict:
        return {
            "type": self.type,
            "payload": self.payload,
            "attempts": self.attempts,
            "error": error,
            "origin": self.stream,
        }


Handler = Callable[[Message], Awaitable[None]]


class MessageBus(ABC):
    """At-least-once bus with consumer groups + DLQ.

    Backends implement the primitives (publish / read / ack / requeue / dead-letter);
    the shared `process` loop turns them into reliable, retrying consumption."""

    @abstractmethod
    async def publish(self, stream: str, type: str, payload: dict) -> str: ...

    @abstractmethod
    async def _ensure_group(self, stream: str, group: str) -> None: ...

    @abstractmethod
    async def _read(self, stream: str, group: str, consumer: str,
                    count: int, block_ms: int) -> list[Message]: ...

    @abstractmethod
    async def _ack(self, stream: str, group: str, message_id: str) -> None: ...

    @abstractmethod
    async def _requeue(self, msg: Message) -> None: ...

    @abstractmethod
    async def _dead_letter(self, msg: Message, error: str) -> None: ...

    @abstractmethod
    async def read_dlq(self, stream: str) -> list[Message]: ...

    @abstractmethod
    async def close(self) -> None: ...

    async def process(
        self,
        stream: str,
        group: str,
        consumer: str,
        handler: Handler,
        *,
        max_attempts: int = 3,
        count: int = 10,
        block_ms: int = 1000,
    ) -> int:
        """Consume one batch, run `handler` per message, ack/retry/DLQ accordingly.

        Returns the number of messages processed (acked + dead-lettered). Call in
        a loop to run a worker. On handler error a message is requeued until
        `max_attempts`, then moved to the DLQ so the stream keeps flowing."""
        await self._ensure_group(stream, group)
        messages = await self._read(stream, group, consumer, count, block_ms)
        handled = 0
        for msg in messages:
            try:
                await handler(msg)
                await self._ack(stream, group, msg.id)
                handled += 1
            except Exception as exc:  # noqa: BLE001 - bus must not crash on handler errors
                await self._ack(stream, group, msg.id)
                if msg.attempts >= max_attempts:
                    await self._dead_letter(msg, str(exc))
                    log.warning("a2a_dead_letter", stream=stream, type=msg.type,
                                attempts=msg.attempts, error=str(exc))
                    handled += 1
                else:
                    await self._requeue(msg)
                    log.info("a2a_retry", stream=stream, type=msg.type,
                             attempt=msg.attempts, error=str(exc))
        return handled
