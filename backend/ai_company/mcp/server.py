"""MCP server exposing the company's tools over the Model Context Protocol.

The same ToolRegistry that agents use in-process is published here as an MCP
server, so external MCP clients (other agents, IDEs, orchestrators) can discover
and call the tools through the standard protocol. Permission scoping is enforced
by passing the caller's role; an MCP client is bound to a role via the
`AICO_MCP_ROLE` environment variable (default: "devops").

Run as a stdio MCP server:

    python -m ai_company.mcp.server         # needs the `mcp` package

If the `mcp` package isn't installed, `build_tool_descriptors()` and
`call_tool()` still provide an in-process gateway with identical semantics, used
by tests and by callers that don't need the wire protocol."""

from __future__ import annotations

import os

from ..observability.logging import get_logger
from ..tools.registry import ToolGateway, build_default_registry

log = get_logger(__name__)

_registry = build_default_registry()
_gateway = ToolGateway(_registry)


def role() -> str:
    return os.environ.get("AICO_MCP_ROLE", "devops")


def build_tool_descriptors() -> list[dict]:
    """Tools visible to the bound role, in MCP tool-descriptor shape."""
    return [
        {"name": t.name, "description": t.description, "inputSchema": t.input_schema}
        for t in _registry.list_for_role(role())
    ]


async def call_tool(name: str, arguments: dict):
    """Invoke a tool through the permission gateway as the bound role."""
    return await _gateway.call(role(), name, arguments)


def _build_mcp_server():
    """Construct a real MCP stdio server if the `mcp` package is available."""
    from mcp.server import Server  # type: ignore
    from mcp.types import TextContent, Tool  # type: ignore

    server = Server("ai-company-os")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return [
            Tool(name=d["name"], description=d["description"],
                 inputSchema={"type": "object", "properties": d["inputSchema"]})
            for d in build_tool_descriptors()
        ]

    @server.call_tool()
    async def handle_call(name: str, arguments: dict) -> list[TextContent]:
        result = await call_tool(name, arguments)
        return [TextContent(type="text", text=str(result))]

    return server


def main() -> None:
    import asyncio

    try:
        from mcp.server.stdio import stdio_server  # type: ignore
    except Exception:
        raise SystemExit(
            "The 'mcp' package is required to run the stdio server "
            "(pip install mcp). The in-process gateway is available without it."
        )

    server = _build_mcp_server()

    async def run() -> None:
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    log.info("mcp_server_starting", role=role())
    asyncio.run(run())


if __name__ == "__main__":
    main()
