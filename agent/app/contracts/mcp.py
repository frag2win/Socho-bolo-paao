"""Public contracts for optional MCP tool integration."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.contracts.common import ToolResult
from app.contracts.context import RequestContext


class McpToolCallRequest(BaseModel):
    """Input for invoking an external MCP tool."""

    tool_name: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class McpAdapter(Protocol):
    """Public interface for invoking external MCP tools."""

    def list_tools(self, ctx: RequestContext) -> ToolResult:
        """Return available MCP tool definitions."""
        ...

    def call_tool(
        self,
        ctx: RequestContext,
        request: McpToolCallRequest,
    ) -> ToolResult:
        """Invoke a named MCP tool with structured arguments."""
        ...
