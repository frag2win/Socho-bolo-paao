"""Verify the Gate C composition wires the real knowledge service and MCP adapter.

These tests use the frozen fixture KB (through `KNOWLEDGE_KB_PATH`) so they stay
stable when the content owner replaces the bundled seed file.
"""

from __future__ import annotations

from pathlib import Path

from app.contracts.context import RequestContext
from app.contracts.knowledge import KnowledgeQueryRequest
from app.contracts.mcp import McpToolCallRequest
from app.core.config import AppSettings, DatabaseSettings, McpSettings, Settings
from app.core.errors import ErrorCode
from app.dependencies.providers import build_production_container
from app.features.knowledge.default import DefaultKnowledgeService
from app.features.mcp.adapter import CatalogMcpAdapter
from app.features.scheduling import InMemoryCalendarGateway
from app.voice.orchestrator import VoiceOrchestrator

FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"


def _settings(tmp_path: Path, *, mcp_enabled: bool) -> Settings:
    return Settings(
        app=AppSettings(env="test", log_level="WARNING"),
        database=DatabaseSettings(sqlite_path=tmp_path / "wired.db"),
        mcp=McpSettings(enabled=mcp_enabled),
    )


def _ctx() -> RequestContext:
    return RequestContext(request_id="req-gate-c", session_id="sess-gate-c")


def test_production_container_wires_real_knowledge_service(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_KB_PATH", str(VALID_KB))
    container = build_production_container(
        _settings(tmp_path, mcp_enabled=False),
        calendar_gateway=InMemoryCalendarGateway(),
    )

    assert isinstance(container.knowledge, DefaultKnowledgeService)
    assert container.knowledge.is_available is True

    result = container.knowledge.search(
        _ctx(),
        KnowledgeQueryRequest(query="what are your hours on sunday"),
    )

    assert result.ok is True
    data = result.data or {}
    assert data["found"] is True
    assert data["chunks"][0]["chunk_id"] == "hours:sunday"
    assert data["chunks"][0]["source"].startswith("knowledge/kb.json#")


def test_production_container_wires_catalog_mcp_adapter(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_KB_PATH", str(VALID_KB))
    container = build_production_container(
        _settings(tmp_path, mcp_enabled=True),
        calendar_gateway=InMemoryCalendarGateway(),
    )

    assert isinstance(container.mcp, CatalogMcpAdapter)

    listed = container.mcp.list_tools(_ctx())
    assert listed.ok is True
    names = {tool["name"] for tool in (listed.data or {})["tools"]}
    assert names == {
        "get_business_hours",
        "get_service_information",
        "get_provider_information",
    }

    found = container.mcp.call_tool(
        _ctx(),
        McpToolCallRequest(tool_name="get_service_information", arguments={"service": "checkup"}),
    )
    assert found.ok is True
    payload = found.data or {}
    assert payload["found"] is True
    assert payload["service"]["id"] == "dental-checkup"
    assert payload["message"]

    missing = container.mcp.call_tool(
        _ctx(),
        McpToolCallRequest(
            tool_name="get_service_information", arguments={"service": "root canal"}
        ),
    )
    assert missing.ok is True
    assert (missing.data or {})["found"] is False


def test_orchestrator_routes_knowledge_and_mcp_tools(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_KB_PATH", str(VALID_KB))
    container = build_production_container(
        _settings(tmp_path, mcp_enabled=True),
        calendar_gateway=InMemoryCalendarGateway(),
    )
    orchestrator = VoiceOrchestrator(container)
    ctx = _ctx()

    knowledge = orchestrator.route_tool(
        ctx,
        tool_name="search_knowledge",
        arguments={"query": "what are your hours on sunday"},
    )
    assert knowledge.ok is True
    knowledge_data = knowledge.data or {}
    assert knowledge_data["found"] is True
    assert "closed on Sunday" in knowledge_data["message"]
    assert knowledge_data["chunks"][0]["chunk_id"] == "hours:sunday"

    hours = orchestrator.route_tool(ctx, tool_name="get_business_hours", arguments={})
    assert hours.ok is True
    assert (hours.data or {})["business_name"] == "Fixture Dental Clinic"
    assert (hours.data or {})["message"]

    unknown = orchestrator.route_tool(ctx, tool_name="get_service_information", arguments={})
    assert unknown.ok is True
    assert (unknown.data or {})["count"] == 4

    bad_tool = orchestrator.route_tool(ctx, tool_name="delete_everything", arguments={})
    assert bad_tool.ok is False
    assert bad_tool.error is not None
    assert bad_tool.error.code == ErrorCode.RESOURCE_NOT_FOUND


def test_disabled_mcp_stays_unavailable(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_KB_PATH", str(VALID_KB))
    container = build_production_container(
        _settings(tmp_path, mcp_enabled=False),
        calendar_gateway=InMemoryCalendarGateway(),
    )

    result = container.mcp.call_tool(
        _ctx(),
        McpToolCallRequest(tool_name="get_business_hours"),
    )

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE
    assert "not enabled" in result.error.message.lower()
