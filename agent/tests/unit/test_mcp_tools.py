"""Unit tests for the pure read-only MCP tool implementations."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from app.features.mcp import tools
from app.infrastructure.knowledge import KnowledgeCatalog, load_catalog

FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"


@pytest.fixture
def catalog() -> KnowledgeCatalog:
    return load_catalog(VALID_KB)


def test_tool_names_are_exactly_the_three_read_only_tools():
    assert set(tools.TOOL_NAMES) == {
        "get_business_hours",
        "get_service_information",
        "get_provider_information",
    }


def test_get_business_hours_shape(catalog: KnowledgeCatalog):
    payload = tools.get_business_hours(catalog)

    assert payload["found"] is True
    assert payload["business_name"] == "Fixture Dental Clinic"
    assert payload["timezone"] == "Asia/Kolkata"
    assert payload["source"] == "knowledge/kb.json#hours"
    assert len(payload["hours"]) == 7
    sunday = payload["hours"][-1]
    assert sunday == {"day": "Sunday", "closed": True, "open": None, "close": None}
    assert "closed on Sunday" in payload["summary"]


def test_get_service_information_lists_all_when_omitted(catalog: KnowledgeCatalog):
    payload = tools.get_service_information(catalog)

    assert payload["found"] is True
    assert payload["count"] == 4
    assert {item["id"] for item in payload["services"]} == {
        "dental-checkup",
        "teeth-cleaning",
        "tooth-filling",
        "teeth-whitening",
    }


@pytest.mark.parametrize("identifier", ["dental-checkup", "Dental Checkup", "checkup"])
def test_get_service_information_matches_id_name_and_alias(
    catalog: KnowledgeCatalog, identifier: str
):
    payload = tools.get_service_information(catalog, identifier)

    assert payload["found"] is True
    service = payload["service"]
    assert service["id"] == "dental-checkup"
    assert service["price_text"] == "₹500"
    assert service["duration_text"] == "30 minutes"
    assert service["providers"][0]["id"] == "dr-sharma"


def test_get_service_information_unknown_returns_options(catalog: KnowledgeCatalog):
    payload = tools.get_service_information(catalog, "root canal")

    assert payload["found"] is False
    assert "root canal" in payload["message"]
    assert "Dental Checkup" in payload["available_services"]


def test_blank_identifier_is_not_treated_as_list_all(catalog: KnowledgeCatalog):
    payload = tools.get_service_information(catalog, "   ")

    assert payload["found"] is False
    assert "available_services" in payload


def test_overlong_identifier_is_rejected(catalog: KnowledgeCatalog):
    payload = tools.get_provider_information(catalog, "x" * 500)

    assert payload["found"] is False
    assert "too long" in payload["message"]


def test_get_provider_information_matches_name_and_role(catalog: KnowledgeCatalog):
    by_name = tools.get_provider_information(catalog, "Priya Rao")
    by_role = tools.get_provider_information(catalog, "Dental Hygienist")

    assert by_name["found"] is True
    assert by_role["found"] is True
    assert by_name["provider"]["id"] == "ms-rao"
    assert by_role["provider"]["id"] == "ms-rao"
    assert by_name["provider"]["services"][0]["id"] == "teeth-cleaning"


def test_get_provider_information_unknown_returns_options(catalog: KnowledgeCatalog):
    payload = tools.get_provider_information(catalog, "Dr. House")

    assert payload["found"] is False
    assert "Dr. House" in payload["message"]
    assert "Dr. Anil Sharma" in payload["available_providers"]


def test_tool_functions_are_pure_and_have_no_write_parameters():
    for name in tools.TOOL_NAMES:
        function = getattr(tools, name)
        parameters = inspect.signature(function).parameters
        assert set(parameters) <= {"catalog", "service", "provider"}
        assert "write" not in name
        assert "delete" not in name
