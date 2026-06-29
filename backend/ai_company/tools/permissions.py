"""Per-agent permission scoping for tool access.

Every tool declares a required scope; every agent role is granted a set of
scopes. The gateway denies any tool call whose scope isn't granted to the
calling role — so the Developer can't open PRs and QA can't rewrite source. This
is the least-privilege model MCP servers enforce at the protocol boundary; we
enforce it in-process and mirror it when exposing tools over MCP."""

from __future__ import annotations


class Scope:
    FS_READ = "fs.read"
    FS_WRITE = "fs.write"
    TEST_RUN = "test.run"
    GITHUB_PR = "github.pr"


# Role -> granted scopes. Unknown roles get nothing (deny by default).
ROLE_SCOPES: dict[str, set[str]] = {
    "ceo": {Scope.FS_READ},
    "dev": {Scope.FS_READ, Scope.FS_WRITE},
    # Specialized engineers all write source; they differ in domain, not privilege.
    "frontend": {Scope.FS_READ, Scope.FS_WRITE},
    "backend": {Scope.FS_READ, Scope.FS_WRITE},
    "database": {Scope.FS_READ, Scope.FS_WRITE},
    "ai": {Scope.FS_READ, Scope.FS_WRITE},
    "qa": {Scope.FS_READ, Scope.TEST_RUN},
    "devops": {Scope.FS_READ, Scope.GITHUB_PR, Scope.FS_WRITE},
    "research": {Scope.FS_READ},
    "docs": {Scope.FS_READ, Scope.FS_WRITE},
}


class PermissionError(Exception):
    """Raised when an agent calls a tool outside its granted scopes."""


def is_allowed(role: str, scope: str) -> bool:
    return scope in ROLE_SCOPES.get(role.lower(), set())


def check(role: str, scope: str) -> None:
    if not is_allowed(role, scope):
        raise PermissionError(
            f"agent '{role}' is not permitted to use scope '{scope}'"
        )
