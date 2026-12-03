"""MCP adapter implementations over the knowledge catalog."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.mcp import McpAdapter, McpToolCallRequest
from app.core.errors import ErrorCode
from app.features.mcp import tools as kb_tools
from app.infrastructure.knowledge import (
    KnowledgeBaseError,
    KnowledgeCatalog,
    default_kb_path,
    load_catalog,
)


class UnconfiguredMcpAdapter:
    """Placeholder McpAdapter until MCP server integration is enabled."""

    def list_tools(self, ctx: RequestContext) -> ToolResult:
        return ToolResult.failure(
            ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
            "MCP integration is not enabled.",
            retryable=False,
        )

    def call_tool(self, ctx: RequestContext, request: McpToolCallRequest) -> ToolResult:
        return ToolResult.failure(
            ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
            "MCP integration is not enabled.",
            retryable=False,
        )


class CatalogMcpAdapter:
    """In-process McpAdapter backed by Dev 3's read-only knowledge MCP tools."""

    def __init__(self, catalog: KnowledgeCatalog) -> None:
        self._catalog = catalog

    def list_tools(self, ctx: RequestContext) -> ToolResult:
        del ctx
        return ToolResult.success(
            {
                "tools": [
                    {
                        "name": kb_tools.GET_BUSINESS_HOURS,
                        "description": "Return weekly opening hours, timezone, and a spoken summary.",
                    },
                    {
                        "name": kb_tools.GET_SERVICE_INFORMATION,
                        "description": "Return service details by name/id/alias, or list all services.",
                    },
                    {
                        "name": kb_tools.GET_PROVIDER_INFORMATION,
                        "description": "Return provider details by name/role/specialty, or list all.",
                    },
                ]
            }
        )

    def call_tool(self, ctx: RequestContext, request: McpToolCallRequest) -> ToolResult:
        del ctx
        name = request.tool_name
        args = request.arguments

        if name == kb_tools.GET_BUSINESS_HOURS:
            payload: dict[str, Any] = kb_tools.get_business_hours(self._catalog)
            payload.setdefault("message", payload.get("summary", ""))
            return ToolResult.success(payload)

        if name == kb_tools.GET_SERVICE_INFORMATION:
            service_arg = args.get("service")
            payload = kb_tools.get_service_information(
                self._catalog,
                str(service_arg) if service_arg is not None else None,
            )
            if "message" not in payload:
                if "service" in payload:
                    svc = payload["service"]
                    payload["message"] = f"{svc['name']}: {svc.get('description', '')}".strip()
                elif "services" in payload:
                    names = ", ".join(s["name"] for s in payload["services"])
                    payload["message"] = f"Available services: {names}."
            return ToolResult.success(payload)

        if name == kb_tools.GET_PROVIDER_INFORMATION:
            provider_arg = args.get("provider")
            payload = kb_tools.get_provider_information(
                self._catalog,
                str(provider_arg) if provider_arg is not None else None,
            )
            if "message" not in payload:
                if "provider" in payload:
                    prov = payload["provider"]
                    payload["message"] = f"{prov['name']} ({prov.get('role', 'Staff')})."
                elif "providers" in payload:
                    names = ", ".join(p["name"] for p in payload["providers"])
                    payload["message"] = f"Available providers: {names}."
            return ToolResult.success(payload)

        return ToolResult.failure(
            ErrorCode.RESOURCE_NOT_FOUND,
            f"MCP tool '{name}' not found.",
            retryable=False,
        )


def build_mcp_adapter(
    *,
    enabled: bool = True,
    kb_path: str | Path | None = None,
) -> McpAdapter:
    """Build the production McpAdapter without raising on missing KB files."""
    if not enabled:
        return UnconfiguredMcpAdapter()
    try:
        catalog = load_catalog(kb_path if kb_path is not None else default_kb_path())
    except KnowledgeBaseError:
        return UnconfiguredMcpAdapter()
    return CatalogMcpAdapter(catalog)
