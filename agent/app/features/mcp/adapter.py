"""MCP adapter foundation."""

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext
from app.contracts.mcp import McpToolCallRequest
from app.core.errors import ErrorCode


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
