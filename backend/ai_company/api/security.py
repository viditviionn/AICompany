"""API-key authentication.

When API_KEY is set, every request must carry a matching `X-API-Key` header (or
`Authorization: Bearer <key>`). When it's empty (the dev default), auth is
disabled so the app still runs with zero configuration. Liveness, docs, and the
OpenAPI schema stay open so health checks and tooling work unauthenticated.

The dependency accepts a Starlette HTTPConnection (the common base of both
Request and WebSocket) so it can be applied app-wide without crashing the
WebSocket route. WebSocket upgrades can't carry custom headers from a browser,
so the feed endpoint authenticates itself via a query token (see api/main.py)
rather than this header check; here we simply skip WS connections."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException
from starlette.requests import HTTPConnection

from ..config import get_settings

# Paths reachable without a key (health checks, interactive docs).
OPEN_PATHS = {"/healthz", "/docs", "/openapi.json", "/redoc"}


def _extract(x_api_key: str | None, authorization: str | None) -> str:
    if x_api_key:
        return x_api_key
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:]
    return ""


def key_matches(provided: str) -> bool:
    """Constant-time check of a provided key against the configured one.

    Returns True when auth is disabled (no key configured)."""
    expected = get_settings().api_key
    if not expected:
        return True
    return bool(provided and hmac.compare_digest(provided, expected))


async def require_api_key(
    conn: HTTPConnection,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    """App-wide auth dependency enforcing the API key when one is configured.

    Open paths and WebSocket upgrades are skipped here (WS auth is handled in the
    endpoint via a query token, since browsers can't set WS headers)."""
    if conn.scope.get("type") == "websocket":
        return
    if conn.url.path in OPEN_PATHS:
        return
    if get_settings().api_key and not key_matches(_extract(x_api_key, authorization)):
        raise HTTPException(status_code=401, detail="invalid or missing API key")
