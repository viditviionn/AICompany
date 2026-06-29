"""MCP tool layer: permission scoping, sandboxing, and the MCP descriptor view."""

import pytest

from ai_company.tools import permissions
from ai_company.tools.permissions import PermissionError, Scope
from ai_company.tools.registry import ToolGateway, build_default_registry


def test_role_scopes():
    assert permissions.is_allowed("devops", Scope.GITHUB_PR)
    assert not permissions.is_allowed("dev", Scope.GITHUB_PR)
    assert permissions.is_allowed("dev", Scope.FS_WRITE)
    assert not permissions.is_allowed("qa", Scope.FS_WRITE)
    assert not permissions.is_allowed("unknown", Scope.FS_READ)


async def test_gateway_denies_out_of_scope():
    gw = ToolGateway(build_default_registry())
    # Developer cannot open PRs.
    with pytest.raises(PermissionError):
        await gw.call("dev", "github_pr", {})


async def test_gateway_allows_in_scope(tmp_path):
    gw = ToolGateway(build_default_registry())
    res = await gw.call("dev", "fs_write",
                        {"workspace": str(tmp_path), "path": "a.txt", "content": "hi"})
    assert res["bytes"] == 2
    read = await gw.call("qa", "fs_read", {"workspace": str(tmp_path), "path": "a.txt"})
    assert read["content"] == "hi"


async def test_fs_sandbox_blocks_traversal(tmp_path):
    gw = ToolGateway(build_default_registry())
    with pytest.raises(ValueError):
        await gw.call("dev", "fs_write",
                      {"workspace": str(tmp_path), "path": "../escape.txt", "content": "x"})


def test_mcp_descriptors_are_role_scoped(monkeypatch):
    from ai_company.mcp import server

    monkeypatch.setenv("AICO_MCP_ROLE", "dev")
    names = {d["name"] for d in server.build_tool_descriptors()}
    assert "fs_write" in names and "github_pr" not in names
