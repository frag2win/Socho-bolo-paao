"""Mock McpAdapter for independent testing."""

from __future__ import annotations

from typing import Any

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.mcp import McpToolCallRequest
from app.core.errors import ErrorCode


class MockMcpAdapter:
    """In-memory mock for MCP tool discovery and execution."""

    def __init__(
        self,
        tools: list[str] | None = None,
        *,
        fail_with: ErrorCode | None = None,
    ) -> None:
        self.tools = list(tools or ["echo"])
        self.fail_with = fail_with
        self.calls: list[dict[str, Any]] = []

    def list_tools(self, ctx: RequestContext) -> ToolResult:
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock MCP list failure.")
        return ToolResult.success({"tools": list(self.tools)})

    def call_tool(self, ctx: RequestContext, request: McpToolCallRequest) -> ToolResult:
        self.calls.append(request.model_dump())
        if self.fail_with is not None:
            return ToolResult.failure(self.fail_with, "Mock MCP call failure.")
        if request.tool_name not in self.tools:
            return ToolResult.failure(
                ErrorCode.RESOURCE_NOT_FOUND,
                f"MCP tool '{request.tool_name}' not found.",
            )
        return ToolResult.success({"tool": request.tool_name, "result": request.arguments})
