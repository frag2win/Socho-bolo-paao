"""Integration tests for the standalone MCP server over the real protocol."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from app.features.mcp import tools
from app.features.mcp.server import main
from app.infrastructure.knowledge import KnowledgeBaseError, load_catalog

FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"
AGENT_ROOT = Path(__file__).parents[2]


@pytest.mark.asyncio
async def test_in_process_server_lists_exactly_three_read_only_tools():
    from app.features.mcp.server import create_server

    server = create_server(load_catalog(VALID_KB))
    async with Client(server) as client:
        result = await client.list_tools()

    names = {tool.name for tool in result.tools}
    assert names == set(tools.TOOL_NAMES)
    for tool in result.tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.idempotent_hint is True


@pytest.mark.asyncio
async def test_in_process_server_calls_all_three_tools():
    from app.features.mcp.server import create_server

    server = create_server(load_catalog(VALID_KB))
    async with Client(server) as client:
        hours = await client.call_tool("get_business_hours", {})
        service = await client.call_tool("get_service_information", {"service": "checkup"})
        provider = await client.call_tool("get_provider_information", {"provider": "Priya Rao"})

    assert hours.is_error is False
    assert hours.structured_content is not None
    assert hours.structured_content["business_name"] == "Fixture Dental Clinic"

    assert service.is_error is False
    assert service.structured_content is not None
    assert service.structured_content["service"]["id"] == "dental-checkup"

    assert provider.is_error is False
    assert provider.structured_content is not None
    assert provider.structured_content["provider"]["id"] == "ms-rao"


@pytest.mark.asyncio
async def test_server_returns_structured_not_found_for_unknown_service():
    from app.features.mcp.server import create_server

    server = create_server(load_catalog(VALID_KB))
    async with Client(server) as client:
        result = await client.call_tool("get_service_information", {"service": "root canal"})

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["found"] is False
    assert result.structured_content["available_services"]


@pytest.mark.asyncio
async def test_stdio_module_entrypoint_round_trips():
    """Start the real `python -m app.features.mcp.server` subprocess and call it."""

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.features.mcp.server"],
        cwd=str(AGENT_ROOT),
        env={**os.environ, "KNOWLEDGE_KB_PATH": str(VALID_KB)},
    )
    async with Client(params) as client:
        listed = await client.list_tools()
        result = await client.call_tool("get_business_hours", {})

    assert {tool.name for tool in listed.tools} == set(tools.TOOL_NAMES)
    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["found"] is True


def test_server_creation_fails_clearly_for_missing_kb(tmp_path: Path):
    from app.features.mcp.server import create_server

    with pytest.raises(KnowledgeBaseError, match="not found"):
        create_server(kb_path=tmp_path / "missing.json")


def test_cli_returns_error_code_for_missing_kb(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    exit_code = main(["--kb-path", str(tmp_path / "missing.json")])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "not found" in captured.err
    assert captured.out == ""


def test_cli_parser_supports_streamable_http():
    from app.features.mcp.server import _build_parser

    args = _build_parser().parse_args(["--transport", "streamable-http", "--port", "9999"])

    assert args.transport == "streamable-http"
    assert args.port == 9999
    assert args.host == "127.0.0.1"
