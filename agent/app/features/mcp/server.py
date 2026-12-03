"""Standalone, read-only MCP server exposing knowledge base tools.

Run with stdio (default) for LiveKit/agent subprocess use, or streamable HTTP
for inspection and deployment::

    uv run python -m app.features.mcp.server
    uv run python -m app.features.mcp.server --transport streamable-http --port 8765

The MCP SDK is imported lazily so the rest of the test suite and the agent can
import this module even in environments where the optional server is untested.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.features.mcp import tools as kb_tools
from app.infrastructure.knowledge import (
    KnowledgeBaseError,
    KnowledgeCatalog,
    load_catalog,
)

if TYPE_CHECKING:  # pragma: no cover - typing-only import
    from mcp.server import MCPServer

SERVER_NAME = "socho-bolo-paao-knowledge"
SERVER_INSTRUCTIONS = (
    "Read-only access to the approved Socho Bolo Paao business knowledge base. "
    "Use these tools for opening hours, service details, and provider details. "
    "Never invent information that is not present in the response."
)


def create_server(
    catalog: KnowledgeCatalog | None = None,
    *,
    kb_path: str | Path | None = None,
) -> MCPServer:
    """Create an MCP server bound to one validated catalog."""

    from mcp.server import MCPServer
    from mcp.types import ToolAnnotations

    resolved_catalog = catalog if catalog is not None else load_catalog(kb_path)
    server = MCPServer(
        name=SERVER_NAME,
        version="1.0.0",
        instructions=SERVER_INSTRUCTIONS,
    )
    read_only = ToolAnnotations(
        read_only_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    )

    @server.tool(name=kb_tools.GET_BUSINESS_HOURS, annotations=read_only)
    def get_business_hours() -> dict[str, Any]:
        """Return the business's weekly opening hours, timezone, and a spoken summary."""

        return kb_tools.get_business_hours(resolved_catalog)

    @server.tool(name=kb_tools.GET_SERVICE_INFORMATION, annotations=read_only)
    def get_service_information(service: str | None = None) -> dict[str, Any]:
        """Return one service by id, name, or alias. Omit `service` to list all services."""

        return kb_tools.get_service_information(resolved_catalog, service)

    @server.tool(name=kb_tools.GET_PROVIDER_INFORMATION, annotations=read_only)
    def get_provider_information(provider: str | None = None) -> dict[str, Any]:
        """Return one provider by id, name, role, or specialty. Omit `provider` to list all."""

        return kb_tools.get_provider_information(resolved_catalog, provider)

    return server


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.features.mcp.server",
        description="Read-only MCP server for the Socho Bolo Paao knowledge base.",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="Transport to serve (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for streamable HTTP (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Bind port for streamable HTTP (default: 8765).",
    )
    parser.add_argument(
        "--kb-path",
        default=None,
        help="Optional path to a knowledge base JSON file (default: bundled kb.json).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code."""

    args = _build_parser().parse_args(argv)
    try:
        catalog = load_catalog(args.kb_path)
    except KnowledgeBaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    server = create_server(catalog)
    if args.transport == "stdio":
        server.run("stdio")
    else:
        server.run(
            "streamable-http",
            host=args.host,
            port=args.port,
            streamable_http_path="/mcp",
        )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
