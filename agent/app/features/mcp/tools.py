"""Pure, read-only MCP tool implementations over the validated knowledge catalog.

These functions deliberately have no dependency on the MCP SDK or on the
`KnowledgeService`; the server layer binds them to MCP tools, and tests can call
them directly.
"""

from __future__ import annotations

from typing import Any

from app.infrastructure.knowledge import KnowledgeCatalog
from app.infrastructure.knowledge.chunking import (
    format_duration,
    format_price,
    summarize_hours,
)

GET_BUSINESS_HOURS = "get_business_hours"
GET_SERVICE_INFORMATION = "get_service_information"
GET_PROVIDER_INFORMATION = "get_provider_information"

TOOL_NAMES: tuple[str, ...] = (
    GET_BUSINESS_HOURS,
    GET_SERVICE_INFORMATION,
    GET_PROVIDER_INFORMATION,
)

_MAX_IDENTIFIER_LENGTH = 120


def get_business_hours(catalog: KnowledgeCatalog) -> dict[str, Any]:
    """Return the weekly opening hours, timezone, and a speakable summary."""

    hours = [
        {
            "day": record.day.capitalize(),
            "closed": record.closed,
            "open": None if record.closed else record.open,
            "close": None if record.closed else record.close,
        }
        for record in catalog.hours
    ]
    return {
        "found": True,
        "business_name": catalog.business.name,
        "timezone": catalog.business.timezone,
        "summary": summarize_hours(catalog.hours),
        "hours": hours,
        "source": "knowledge/kb.json#hours",
    }


def get_service_information(
    catalog: KnowledgeCatalog, service: str | None = None
) -> dict[str, Any]:
    """Return one service by id/name/alias, or list every service when omitted."""

    identifier, problem = _clean_identifier(service)
    if problem is not None:
        return _not_found(problem, "available_services", _service_names(catalog))

    if identifier is None:
        return {
            "found": True,
            "services": [_service_payload(catalog, item) for item in catalog.services],
            "count": len(catalog.services),
            "source": "knowledge/kb.json#services",
        }

    record = catalog.service(identifier)
    if record is None:
        return _not_found(
            f"I don't have information about a service called '{identifier}'.",
            "available_services",
            _service_names(catalog),
        )
    return {
        "found": True,
        "service": _service_payload(catalog, record),
        "source": f"knowledge/kb.json#services/{record.id}",
    }


def get_provider_information(
    catalog: KnowledgeCatalog, provider: str | None = None
) -> dict[str, Any]:
    """Return one provider by id/name/role/specialty, or list all when omitted."""

    identifier, problem = _clean_identifier(provider)
    if problem is not None:
        return _not_found(problem, "available_providers", _provider_names(catalog))

    if identifier is None:
        return {
            "found": True,
            "providers": [_provider_payload(catalog, item) for item in catalog.providers],
            "count": len(catalog.providers),
            "source": "knowledge/kb.json#providers",
        }

    record = catalog.provider(identifier)
    if record is None:
        return _not_found(
            f"I don't have information about a provider called '{identifier}'.",
            "available_providers",
            _provider_names(catalog),
        )
    return {
        "found": True,
        "provider": _provider_payload(catalog, record),
        "source": f"knowledge/kb.json#providers/{record.id}",
    }


def _clean_identifier(value: str | None) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    cleaned = value.strip()
    if not cleaned:
        return None, "Please provide a service or provider name to look up."
    if len(cleaned) > _MAX_IDENTIFIER_LENGTH:
        return None, "That name is too long. Please ask for a service or provider by name."
    return cleaned, None


def _not_found(message: str, key: str, options: list[str]) -> dict[str, Any]:
    return {"found": False, "message": message, key: options}


def _service_names(catalog: KnowledgeCatalog) -> list[str]:
    return [item.name for item in catalog.services]


def _provider_names(catalog: KnowledgeCatalog) -> list[str]:
    return [item.name for item in catalog.providers]


def _service_payload(catalog: KnowledgeCatalog, record: Any) -> dict[str, Any]:
    providers = catalog.providers_for_service(record)
    return {
        "id": record.id,
        "name": record.name,
        "aliases": list(record.aliases),
        "description": record.description,
        "duration_minutes": record.duration_minutes,
        "duration_text": format_duration(record.duration_minutes) or None,
        "price": record.price,
        "currency": record.currency,
        "price_text": format_price(record.price, record.currency) or None,
        "providers": [{"id": item.id, "name": item.name, "role": item.role} for item in providers],
    }


def _provider_payload(catalog: KnowledgeCatalog, record: Any) -> dict[str, Any]:
    services = catalog.services_for_provider(record.id)
    return {
        "id": record.id,
        "name": record.name,
        "role": record.role,
        "specialties": list(record.specialties),
        "bio": record.bio,
        "services": [{"id": item.id, "name": item.name} for item in services],
    }


# Re-exported names for the server layer and tests.
__all__ = [
    "GET_BUSINESS_HOURS",
    "GET_PROVIDER_INFORMATION",
    "GET_SERVICE_INFORMATION",
    "TOOL_NAMES",
    "get_business_hours",
    "get_provider_information",
    "get_service_information",
]
