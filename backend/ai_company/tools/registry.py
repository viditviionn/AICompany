"""Tool registry + permission-enforcing gateway.

Tools are declared once with a name, description, JSON-schema-ish input spec,
required scope, and an async handler. The gateway is the single entry point
agents use to invoke tools; it enforces per-agent scopes (permissions.py),
audits every call, and is the same registry the MCP server exposes over the
wire — so in-process callers and external MCP clients see one consistent,
permission-scoped tool surface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from ..observability.logging import get_logger
from . import permissions

log = get_logger(__name__)

ToolHandler = Callable[[dict], Awaitable[Any]]


@dataclass
class ToolSpec:
    name: str
    description: str
    scope: str
    input_schema: dict
    handler: ToolHandler


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def list_for_role(self, role: str) -> list[ToolSpec]:
        return [t for t in self._tools.values() if permissions.is_allowed(role, t.scope)]


class ToolGateway:
    """Binds a registry to an optional audit sink (the activity feed)."""

    def __init__(self, registry: ToolRegistry, audit: Callable[[str, str], Awaitable[None]] | None = None) -> None:
        self.registry = registry
        self._audit = audit

    async def call(self, role: str, name: str, args: dict) -> Any:
        spec = self.registry.get(name)
        if spec is None:
            raise KeyError(f"unknown tool '{name}'")
        permissions.check(role, spec.scope)  # raises PermissionError if denied
        log.info("tool_call", role=role, tool=name, scope=spec.scope)
        if self._audit:
            await self._audit(role.upper(), f"tool:{name}")
        return await spec.handler(args)


def build_default_registry() -> ToolRegistry:
    """Register the built-in tools (filesystem, test runner, GitHub)."""
    from .builtins import filesystem_read, filesystem_write, github_pr, run_tests

    registry = ToolRegistry()
    registry.register(ToolSpec(
        name="fs_read", description="Read a file from the project workspace.",
        scope=permissions.Scope.FS_READ,
        input_schema={"path": "string"}, handler=filesystem_read,
    ))
    registry.register(ToolSpec(
        name="fs_write", description="Write a file into the project workspace.",
        scope=permissions.Scope.FS_WRITE,
        input_schema={"path": "string", "content": "string"}, handler=filesystem_write,
    ))
    registry.register(ToolSpec(
        name="run_tests", description="Run the test suite in a workspace directory.",
        scope=permissions.Scope.TEST_RUN,
        input_schema={"workspace": "string"}, handler=run_tests,
    ))
    registry.register(ToolSpec(
        name="github_pr", description="Open (or simulate) a GitHub pull request.",
        scope=permissions.Scope.GITHUB_PR,
        input_schema={"workspace": "string", "title": "string", "requirement": "string",
                      "artifacts": "object", "qa_passed": "boolean",
                      "qa_report": "string", "revision": "number"},
        handler=github_pr,
    ))
    return registry
