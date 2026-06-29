"""API-layer tests: auth enforcement, wiring, and the metrics endpoint.

Auth logic is tested directly against `require_api_key` (deterministic, no
lru_cache/env races), plus a wiring assertion that the dependency is installed
app-wide. The metrics endpoint and the open-path exemption are exercised
end-to-end via httpx ASGITransport."""

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from ai_company.api import security
from ai_company.api.main import app
from ai_company.api.security import require_api_key
from ai_company.config import Settings


def _force_settings(monkeypatch, **kw):
    """Pin the settings the security module sees, bypassing the lru_cache."""
    settings = Settings(**kw)
    monkeypatch.setattr(security, "get_settings", lambda: settings)


class _Req:
    """Minimal stand-in for a Starlette HTTPConnection (reads .scope + .url.path)."""

    def __init__(self, path: str = "/projects", conn_type: str = "http") -> None:
        self.scope = {"type": conn_type}
        self.url = type("U", (), {"path": path})()


async def test_auth_disabled_when_no_key(monkeypatch):
    _force_settings(monkeypatch, api_key="")
    await require_api_key(_Req(), None, None)  # no exception regardless of headers


async def test_auth_denies_missing_key(monkeypatch):
    _force_settings(monkeypatch, api_key="secret-key")
    with pytest.raises(HTTPException) as exc:
        await require_api_key(_Req(), None, None)
    assert exc.value.status_code == 401


async def test_auth_accepts_correct_key_both_forms(monkeypatch):
    _force_settings(monkeypatch, api_key="secret-key")
    await require_api_key(_Req(), "secret-key", None)         # X-API-Key
    await require_api_key(_Req(), None, "Bearer secret-key")  # Authorization: Bearer


async def test_auth_denies_wrong_key(monkeypatch):
    _force_settings(monkeypatch, api_key="secret-key")
    with pytest.raises(HTTPException):
        await require_api_key(_Req(), "nope", None)


async def test_open_paths_skip_auth(monkeypatch):
    _force_settings(monkeypatch, api_key="secret-key")
    # Health check needs no key even when auth is enabled.
    await require_api_key(_Req("/healthz"), None, None)


async def test_websocket_skips_header_auth(monkeypatch):
    # WS connections can't carry headers; the global dependency must not 401 them
    # (the endpoint authenticates via a ?key= query token instead).
    _force_settings(monkeypatch, api_key="secret-key")
    await require_api_key(_Req("/ws", conn_type="websocket"), None, None)


def test_auth_dependency_is_installed_app_wide():
    deps = [d.dependency for d in app.router.dependencies]
    assert require_api_key in deps


async def test_healthz_open_over_http(monkeypatch):
    monkeypatch.setenv("API_KEY", "secret-key")
    from ai_company.config import get_settings
    get_settings.cache_clear()
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            assert (await c.get("/healthz")).status_code == 200
            assert (await c.get("/projects")).status_code == 401


async def test_metrics_endpoint_aggregates():
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            await c.post("/projects", json={"requirement": "Build a slugify utility", "wait": True})
            m = (await c.get("/metrics")).json()
            assert m["projects"] >= 1
            assert m["by_status"].get("completed", 0) >= 1
            assert m["total_cost_usd"] >= 0
