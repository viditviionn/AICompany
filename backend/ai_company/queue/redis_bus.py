"""Redis Streams A2A bus (production backend).

Uses Redis Streams with consumer groups for durable, at-least-once delivery:
XADD to publish, XREADGROUP to consume, XACK to confirm. Retries and the DLQ are
modelled explicitly — on failure the message is re-XADDed (attempt incremented)
or, once exhausted, XADDed to `{stream}.dlq` — so semantics match the in-memory
backend exactly. Requires the `redis` extra (pip install '.[redis]')."""

from __future__ import annotations

import json

from .base import Message, MessageBus


class RedisStreamsBus(MessageBus):
    def __init__(self, url: str) -> None:
        from redis.asyncio import from_url  # lazy: only on the real path

        self._redis = from_url(url, decode_responses=True)

    async def publish(self, stream: str, type: str, payload: dict, attempts: int = 1) -> str:
        return await self._redis.xadd(
            stream, {"type": type, "payload": json.dumps(payload), "attempts": attempts}
        )

    async def _ensure_group(self, stream: str, group: str) -> None:
        try:
            await self._redis.xgroup_create(stream, group, id="0", mkstream=True)
        except Exception as exc:  # BUSYGROUP — group already exists
            if "BUSYGROUP" not in str(exc):
                raise

    async def _read(self, stream: str, group: str, consumer: str,
                    count: int, block_ms: int) -> list[Message]:
        resp = await self._redis.xreadgroup(
            group, consumer, {stream: ">"}, count=count, block=block_ms
        )
        out: list[Message] = []
        for _stream, entries in resp or []:
            for msg_id, fields in entries:
                out.append(Message(
                    id=msg_id,
                    stream=stream,
                    type=fields.get("type", ""),
                    payload=json.loads(fields.get("payload", "{}")),
                    attempts=int(fields.get("attempts", 1)),
                ))
        return out

    async def _ack(self, stream: str, group: str, message_id: str) -> None:
        await self._redis.xack(stream, group, message_id)

    async def _requeue(self, msg: Message) -> None:
        await self.publish(msg.stream, msg.type, msg.payload, attempts=msg.attempts + 1)

    async def _dead_letter(self, msg: Message, error: str) -> None:
        await self._redis.xadd(f"{msg.stream}.dlq", {
            "type": msg.type,
            "payload": json.dumps(msg.dlq_record(error)),
            "attempts": msg.attempts,
        })

    async def read_dlq(self, stream: str) -> list[Message]:
        entries = await self._redis.xrange(f"{stream}.dlq")
        return [
            Message(id=mid, stream=f"{stream}.dlq", type=f.get("type", ""),
                    payload=json.loads(f.get("payload", "{}")),
                    attempts=int(f.get("attempts", 1)))
            for mid, f in entries
        ]

    async def close(self) -> None:
        await self._redis.aclose()
