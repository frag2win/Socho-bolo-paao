"""Unit tests for structured AI usage and cost logging."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.infrastructure.observability import AIUsageRecord, CostLogger

_COST_LOGGER_NAME = "app.infrastructure.observability.cost_logger"


def _last_usage_event(caplog: pytest.LogCaptureFixture):
    return next(
        record
        for record in reversed(caplog.records)
        if record.name == _COST_LOGGER_NAME
        and getattr(record, "extra_fields", {}).get("event") == "ai_usage"
    )


def test_cost_logger_records_usage_and_supplied_cost(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.INFO, logger=_COST_LOGGER_NAME)

    record = CostLogger().log_usage(
        provider="openai",
        model="gpt-4.1-mini",
        input_tokens=120,
        output_tokens=35,
        cost_amount=Decimal("0.0042"),
        currency="USD",
    )

    assert record.provider == "openai"
    assert record.model == "gpt-4.1-mini"
    assert record.input_tokens == 120
    assert record.output_tokens == 35
    assert record.cost_amount == Decimal("0.0042")
    assert record.currency == "USD"
    assert record.timestamp.tzinfo == UTC

    event = _last_usage_event(caplog).extra_fields
    assert event["provider"] == "openai"
    assert event["model"] == "gpt-4.1-mini"
    assert event["input_tokens"] == 120
    assert event["output_tokens"] == 35
    assert event["cost_amount"] == "0.0042"
    assert event["currency"] == "USD"


def test_missing_optional_usage_information_stays_unknown(caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.INFO, logger=_COST_LOGGER_NAME)

    record = CostLogger().log_usage(provider="assemblyai", model="universal-streaming")

    assert record.input_tokens is None
    assert record.output_tokens is None
    assert record.cost_amount is None
    assert record.currency is None
    event = _last_usage_event(caplog).extra_fields
    assert event["input_tokens"] is None
    assert event["output_tokens"] is None
    assert event["cost_amount"] is None
    assert event["currency"] is None


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("openai", "gpt-4.1-mini"),
        ("cartesia", "sonic-3"),
    ],
)
def test_logger_records_the_provider_and_model_as_given(provider: str, model: str):
    record = CostLogger().log_usage(provider=provider, model=model)

    assert record.provider == provider
    assert record.model == model


@pytest.mark.parametrize(
    "usage",
    [
        {"provider": "", "model": "model-a"},
        {"provider": "provider-a", "model": "  "},
        {"provider": "provider-a", "model": "model-a", "input_tokens": -1},
        {"provider": "provider-a", "model": "model-a", "output_tokens": -1},
        {"provider": "provider-a", "model": "model-a", "cost_amount": Decimal("-0.01")},
        {"provider": "provider-a", "model": "model-a", "currency": "  "},
        {"provider": "provider-a", "model": "model-a", "timestamp": datetime(2026, 1, 1)},
    ],
)
def test_invalid_usage_values_raise_validation_error(usage: dict[str, Any]):
    with pytest.raises(ValidationError):
        CostLogger().log_usage(**usage)


def test_explicit_timestamp_is_normalized_to_utc():
    local_timestamp = datetime(
        2026,
        12,
        3,
        9,
        0,
        tzinfo=timezone(timedelta(hours=5, minutes=30)),
    )

    record = CostLogger().log_usage(
        provider="provider-a",
        model="model-a",
        timestamp=local_timestamp,
    )

    assert record.timestamp == datetime(2026, 12, 3, 3, 30, tzinfo=UTC)


def test_usage_record_can_be_created_with_its_default_timestamp():
    record = AIUsageRecord(provider="provider-a", model="model-a")

    assert record.timestamp.tzinfo == UTC
