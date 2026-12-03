"""Load, validate, and index the structured knowledge base document."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.infrastructure.knowledge.models import (
    BusinessInfo,
    FaqRecord,
    HoursRecord,
    KnowledgeBase,
    PolicyRecord,
    ProviderRecord,
    ServiceRecord,
)
from app.infrastructure.knowledge.text import normalize_key

DEFAULT_KB_FILENAME = "kb.json"
KNOWLEDGE_KB_PATH_ENV = "KNOWLEDGE_KB_PATH"


class KnowledgeBaseError(Exception):
    """Raised when the knowledge base is missing, unreadable, or invalid."""


def default_kb_path() -> Path:
    """Return the bundled knowledge base path, honoring `KNOWLEDGE_KB_PATH`."""

    override = os.getenv(KNOWLEDGE_KB_PATH_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return Path(__file__).parent / "data" / DEFAULT_KB_FILENAME


def load_knowledge_base(path: str | Path | None = None) -> KnowledgeBase:
    """Read and validate one knowledge base JSON document."""

    kb_path = Path(path).expanduser() if path is not None else default_kb_path()
    try:
        raw: Any = json.loads(kb_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise KnowledgeBaseError(f"Knowledge base file not found: {kb_path}") from exc
    except OSError as exc:
        raise KnowledgeBaseError(f"Knowledge base file could not be read: {kb_path}") from exc
    except json.JSONDecodeError as exc:
        raise KnowledgeBaseError(
            f"Knowledge base is not valid JSON ({kb_path}): {exc.msg} at line {exc.lineno}"
        ) from exc

    try:
        return KnowledgeBase.model_validate(raw)
    except PydanticValidationError as exc:
        raise KnowledgeBaseError(
            f"Knowledge base failed validation ({kb_path}): {_summarize_validation(exc)}"
        ) from exc


def _summarize_validation(exc: PydanticValidationError) -> str:
    parts: list[str] = []
    for error in exc.errors()[:5]:
        location = ".".join(str(item) for item in error["loc"])
        parts.append(f"{location or '<root>'}: {error['msg']}")
    if len(exc.errors()) > 5:
        parts.append("...")
    return "; ".join(parts)


class KnowledgeCatalog:
    """Validated, read-only view over the knowledge base with deterministic lookups."""

    def __init__(self, knowledge: KnowledgeBase) -> None:
        self.knowledge = knowledge
        self.business: BusinessInfo = knowledge.business
        self.hours: tuple[HoursRecord, ...] = tuple(knowledge.hours)
        self.services: tuple[ServiceRecord, ...] = tuple(knowledge.services)
        self.providers: tuple[ProviderRecord, ...] = tuple(knowledge.providers)
        self.policies: tuple[PolicyRecord, ...] = tuple(knowledge.policies)
        self.faqs: tuple[FaqRecord, ...] = tuple(knowledge.faqs)

        self._services_by_id = {item.id: item for item in self.services}
        self._providers_by_id = {item.id: item for item in self.providers}
        self._hours_by_day = {item.day: item for item in self.hours}

    # -- hours -----------------------------------------------------------
    def hours_for(self, day: str) -> HoursRecord | None:
        return self._hours_by_day.get(day.strip().lower())

    # -- services --------------------------------------------------------
    def service(self, identifier: str) -> ServiceRecord | None:
        """Find a service by id, name, or alias (case/plural insensitive)."""

        return _match_record(
            identifier,
            self.services,
            id_getter=lambda item: item.id,
            name_getter=lambda item: item.name,
            alias_getter=lambda item: item.aliases,
        )

    def services_for_provider(self, provider_id: str) -> list[ServiceRecord]:
        provider = self._providers_by_id.get(provider_id)
        if provider is None:
            return []
        return [
            service
            for service in self.services
            if provider_id in service.provider_ids or service.id in provider.service_ids
        ]

    def providers_for_service(self, service: ServiceRecord) -> list[ProviderRecord]:
        return [
            provider
            for provider in self.providers
            if provider.id in service.provider_ids or service.id in provider.service_ids
        ]

    # -- providers -------------------------------------------------------
    def provider(self, identifier: str) -> ProviderRecord | None:
        """Find a provider by id, name, role, or specialty (case insensitive)."""

        return _match_record(
            identifier,
            self.providers,
            id_getter=lambda item: item.id,
            name_getter=lambda item: item.name,
            alias_getter=lambda item: [item.role, *item.specialties],
        )


def _match_record(
    identifier: str,
    records: tuple[Any, ...],
    *,
    id_getter: Any,
    name_getter: Any,
    alias_getter: Any,
) -> Any | None:
    wanted = normalize_key(identifier)
    if not wanted:
        return None
    for record in records:
        candidates = {id_getter(record), name_getter(record), *alias_getter(record)}
        if any(normalize_key(candidate) == wanted for candidate in candidates):
            return record
    return None


def load_catalog(path: str | Path | None = None) -> KnowledgeCatalog:
    """Load and validate the catalog in one call."""

    return KnowledgeCatalog(load_knowledge_base(path))
