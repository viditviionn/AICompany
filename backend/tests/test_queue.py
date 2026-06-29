"""A2A message bus: delivery, retries, and dead-lettering (in-memory backend)."""

from ai_company.queue.memory_bus import InMemoryBus


async def test_publish_and_consume():
    bus = InMemoryBus()
    await bus.publish("tasks", "build", {"id": 1})

    seen = []

    async def handler(msg):
        seen.append(msg.payload["id"])

    handled = await bus.process("tasks", "g", "c1", handler, block_ms=0)
    assert handled == 1
    assert seen == [1]


async def test_retry_then_dead_letter():
    bus = InMemoryBus()
    await bus.publish("tasks", "build", {"id": 7})
    attempts = []

    async def always_fails(msg):
        attempts.append(msg.attempts)
        raise RuntimeError("boom")

    # max_attempts=3 -> delivered as attempts 1,2,3 then dead-lettered.
    for _ in range(5):
        await bus.process("tasks", "g", "c1", always_fails, max_attempts=3, block_ms=0)

    assert attempts == [1, 2, 3]
    dlq = await bus.read_dlq("tasks")
    assert len(dlq) == 1
    assert dlq[0].payload["error"] == "boom"
    assert dlq[0].payload["attempts"] == 3


async def test_retry_then_succeeds():
    bus = InMemoryBus()
    await bus.publish("tasks", "build", {"id": 9})
    calls = {"n": 0}

    async def flaky(msg):
        calls["n"] += 1
        if msg.attempts < 2:
            raise RuntimeError("transient")

    await bus.process("tasks", "g", "c1", flaky, max_attempts=3, block_ms=0)  # fails, requeue
    await bus.process("tasks", "g", "c1", flaky, max_attempts=3, block_ms=0)  # succeeds

    assert calls["n"] == 2
    assert await bus.read_dlq("tasks") == []
