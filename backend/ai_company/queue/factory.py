"""Build the configured A2A bus, with safe fallback to the in-memory backend."""

from __future__ import annotations

from ..config import get_settings
from ..observability.logging import get_logger
from .base import MessageBus
from .memory_bus import InMemoryBus

log = get_logger(__name__)

_bus: MessageBus | None = None


def get_bus() -> MessageBus:
    """Process-wide singleton bus."""
    global _bus
    if _bus is None:
        settings = get_settings()
        if settings.a2a_backend() == "redis":
            try:
                from .redis_bus import RedisStreamsBus

                _bus = RedisStreamsBus(settings.redis_url)
                log.info("a2a_bus", backend="redis")
            except Exception as exc:  # SDK missing / bad URL -> degrade gracefully
                log.warning("a2a_bus_init_failed", error=str(exc))
                _bus = InMemoryBus()
        else:
            _bus = InMemoryBus()
            log.info("a2a_bus", backend="memory")
    return _bus


def reset_bus() -> None:
    """Test helper: drop the singleton so the next get_bus() rebuilds it."""
    global _bus
    _bus = None
