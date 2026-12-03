"""Validated knowledge base schema shared by the Knowledge feature and MCP server.

The knowledge base is intentionally a small, structured JSON document so that
content can be reviewed by humans and served identically by retrieval and by
the read-only MCP tools.
"""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_TIME_RE = re.compile(r"^(?P<hour>[01]\d|2[0-3]):(?P<minute>[0-5]\d)$")

DAY_NAMES: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

_Slug = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$")]


def _validate_clock(value: str) -> str:
    if not _TIME_RE.match(value):
        raise ValueError(f"Expected 24-hour HH:MM time, got {value!r}")
    return value


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BusinessInfo(_Record):
    """Top-level business identity used in spoken answers and MCP responses."""

    name: str = Field(min_length=1, max_length=160)
    timezone: str = Field(default="UTC", min_length=1, max_length=80)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=400)
    description: str | None = Field(default=None, max_length=1000)


class HoursRecord(_Record):
    """Opening hours for one day of the week."""

    day: str
    closed: bool = False
    open: str | None = None
    close: str | None = None

    @field_validator("day")
    @classmethod
    def _validate_day(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in DAY_NAMES:
            raise ValueError(f"Unknown day {value!r}; expected one of {', '.join(DAY_NAMES)}")
        return normalized

    @field_validator("open", "close")
    @classmethod
    def _validate_time(cls, value: str | None) -> str | None:
        return None if value is None else _validate_clock(value)

    @model_validator(mode="after")
    def _validate_range(self) -> HoursRecord:
        if self.closed:
            return self
        if self.open is None or self.close is None:
            raise ValueError(f"{self.day}: open and close are required when not closed")
        if self.open >= self.close:
            raise ValueError(f"{self.day}: open ({self.open}) must be before close ({self.close})")
        return self


class ServiceRecord(_Record):
    """A bookable service offered by the business."""

    id: _Slug
    name: str = Field(min_length=1, max_length=160)
    aliases: list[str] = Field(default_factory=list)
    description: str = Field(min_length=1, max_length=1000)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    price: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=1, max_length=8)
    provider_ids: list[str] = Field(default_factory=list)

    @field_validator("aliases")
    @classmethod
    def _clean_aliases(cls, values: list[str]) -> list[str]:
        return [value for value in (item.strip() for item in values) if value]


class ProviderRecord(_Record):
    """A staff member who delivers services."""

    id: _Slug
    name: str = Field(min_length=1, max_length=160)
    role: str = Field(min_length=1, max_length=120)
    specialties: list[str] = Field(default_factory=list)
    service_ids: list[str] = Field(default_factory=list)
    bio: str | None = Field(default=None, max_length=1000)


class PolicyRecord(_Record):
    """A business policy answer such as cancellation or late arrival."""

    id: _Slug
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=2000)


class FaqRecord(_Record):
    """A curated frequently asked question and its approved answer."""

    id: _Slug
    question: str = Field(min_length=1, max_length=400)
    answer: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="general", min_length=1, max_length=64)
    aliases: list[str] = Field(default_factory=list)


class KnowledgeBase(_Record):
    """The complete validated knowledge base document."""

    version: int = Field(default=1, ge=1)
    business: BusinessInfo
    hours: list[HoursRecord] = Field(default_factory=list)
    services: list[ServiceRecord] = Field(default_factory=list)
    providers: list[ProviderRecord] = Field(default_factory=list)
    policies: list[PolicyRecord] = Field(default_factory=list)
    faqs: list[FaqRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_references(self) -> KnowledgeBase:
        service_ids = _unique_ids("service", [item.id for item in self.services])
        provider_ids = _unique_ids("provider", [item.id for item in self.providers])
        _unique_ids("policy", [item.id for item in self.policies])
        _unique_ids("faq", [item.id for item in self.faqs])
        _unique_ids("hours", [item.day for item in self.hours])

        for service in self.services:
            missing = [pid for pid in service.provider_ids if pid not in provider_ids]
            if missing:
                raise ValueError(
                    f"service {service.id!r} references unknown provider(s): {', '.join(missing)}"
                )
        for provider in self.providers:
            missing = [sid for sid in provider.service_ids if sid not in service_ids]
            if missing:
                raise ValueError(
                    f"provider {provider.id!r} references unknown service(s): {', '.join(missing)}"
                )
        return self


def _unique_ids(kind: str, values: list[str]) -> set[str]:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"Duplicate {kind} id: {value!r}")
        seen.add(value)
    return seen
