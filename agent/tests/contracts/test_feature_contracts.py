"""Contract tests verifying real, unconfigured, and mock implementations conform to Protocols."""

from __future__ import annotations

from zoneinfo import ZoneInfo

from app.contracts.context import RequestContext
from app.contracts.handoff import HandoffRequest, HandoffService
from app.contracts.knowledge import KnowledgeChunk, KnowledgeQueryRequest, KnowledgeService
from app.contracts.mcp import McpAdapter, McpToolCallRequest
from app.contracts.scheduling import SchedulingService
from app.core.errors import ErrorCode
from app.features.handoff import MockHandoffService, UnconfiguredHandoffService
from app.features.knowledge import MockKnowledgeService, UnconfiguredKnowledgeService
from app.features.mcp import MockMcpAdapter, UnconfiguredMcpAdapter
from app.features.scheduling import (
    DefaultSchedulingService,
    InMemoryCalendarGateway,
    MockSchedulingService,
)


def test_scheduling_implementations_satisfy_protocol():
    real_svc = DefaultSchedulingService(
        calendar=InMemoryCalendarGateway(),
        tz=ZoneInfo("America/New_York"),
    )
    mock_svc = MockSchedulingService()
    assert isinstance(real_svc, SchedulingService)
    assert isinstance(mock_svc, SchedulingService)


def test_knowledge_implementations_satisfy_protocol(unverified_ctx: RequestContext):
    unconfigured = UnconfiguredKnowledgeService()
    mock = MockKnowledgeService(
        chunks=[KnowledgeChunk(chunk_id="c1", source="faq.md", content="Open 9-5", score=0.95)]
    )
    assert isinstance(unconfigured, KnowledgeService)
    assert isinstance(mock, KnowledgeService)

    res_unconf = unconfigured.search(unverified_ctx, KnowledgeQueryRequest(query="hours"))
    assert res_unconf.ok is False
    assert res_unconf.error is not None
    assert res_unconf.error.code == ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE

    res_mock = mock.search(unverified_ctx, KnowledgeQueryRequest(query="hours"))
    assert res_mock.ok is True
    assert res_mock.data is not None and res_mock.data["count"] == 1


def test_handoff_implementations_satisfy_protocol(unverified_ctx: RequestContext):
    unconfigured = UnconfiguredHandoffService()
    mock = MockHandoffService()
    assert isinstance(unconfigured, HandoffService)
    assert isinstance(mock, HandoffService)

    req = HandoffRequest(reason="Billing question", summary="Caller needs invoice copy.")
    assert unconfigured.request_handoff(unverified_ctx, req).ok is False
    res_mock = mock.request_handoff(unverified_ctx, req)
    assert res_mock.ok is True
    assert res_mock.data is not None and res_mock.data["status"] == "queued"


def test_mcp_implementations_satisfy_protocol(unverified_ctx: RequestContext):
    unconfigured = UnconfiguredMcpAdapter()
    mock = MockMcpAdapter(tools=["lookup_patient"])
    assert isinstance(unconfigured, McpAdapter)
    assert isinstance(mock, McpAdapter)

    assert unconfigured.list_tools(unverified_ctx).ok is False
    assert mock.list_tools(unverified_ctx).ok is True
    assert (
        mock.call_tool(
            unverified_ctx, McpToolCallRequest(tool_name="lookup_patient", arguments={"id": 1})
        ).ok
        is True
    )
    missing = mock.call_tool(unverified_ctx, McpToolCallRequest(tool_name="unknown"))
    assert missing.ok is False
    assert missing.error is not None and missing.error.code == ErrorCode.RESOURCE_NOT_FOUND
