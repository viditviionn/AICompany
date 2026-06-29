"""Human-in-the-loop approval registry.

When HUMAN_APPROVAL is enabled, the CEO review gate pauses and waits here for a
human decision instead of auto-approving. A pipeline run calls `request()` and
awaits; the API's decision endpoint calls `resolve()` to release it. If no human
responds within the configured timeout, the run falls back to the CEO's
recommendation so a project can never hang forever.

Process-wide singleton: the API and the run task share one event loop, so an
asyncio.Future is the right primitive (swap for a Redis pub/sub key when running
the API and workers as separate processes)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from ..observability.logging import get_logger

log = get_logger(__name__)


@dataclass
class Decision:
    decision: str  # "approve" | "reject"
    notes: str
    source: str  # "human" | "timeout"
    payload: dict | None = None  # optional edits the human supplied (e.g. revised tasks)


class ApprovalRegistry:
    def __init__(self) -> None:
        self._pending: dict[int, asyncio.Future[Decision]] = {}

    def is_pending(self, project_id: int) -> bool:
        fut = self._pending.get(project_id)
        return fut is not None and not fut.done()

    async def request(self, project_id: int, *, timeout: float,
                      fallback: Decision) -> Decision:
        """Block until a human resolves this project, or until timeout."""
        loop = asyncio.get_event_loop()
        fut: asyncio.Future[Decision] = loop.create_future()
        self._pending[project_id] = fut
        try:
            if timeout and timeout > 0:
                return await asyncio.wait_for(asyncio.shield(fut), timeout=timeout)
            return await fut
        except asyncio.TimeoutError:
            log.info("approval_timeout", project_id=project_id,
                     fallback=fallback.decision)
            return fallback
        finally:
            self._pending.pop(project_id, None)

    def resolve(self, project_id: int, decision: str, notes: str = "",
                payload: dict | None = None) -> bool:
        """Release a waiting run with a human decision. Returns False if none waiting.

        `payload` carries optional human edits (e.g. a revised task list at the
        plan gate) back to the waiting pipeline node."""
        fut = self._pending.get(project_id)
        if fut is None or fut.done():
            return False
        fut.set_result(Decision(decision=decision, notes=notes, source="human",
                                payload=payload))
        return True


# Process-wide singletons shared by the API and run tasks.
# Separate registries so the plan gate and the final review gate never collide
# (both key by project_id, but a project can sit at only one gate at a time —
# distinct registries keep the API endpoints unambiguous).
approvals = ApprovalRegistry()       # final review gate (after QA)
plan_approvals = ApprovalRegistry()  # plan gate (after CEO planning)
