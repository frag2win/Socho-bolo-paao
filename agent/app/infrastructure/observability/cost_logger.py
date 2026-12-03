"""Structured logging for AI provider usage and supplied cost information."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.core.logging import get_logger

logger = get_logger(__name__)


class AIUsageRecord(BaseModel):
    """Validated usage and cost data for one provider/model interaction."""

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cost_amount: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("provider", "model")
    @classmethod
    def _require_non_blank_identifier(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Provider and model must not be blank.")
        return value

    @field_validator("currency")
    @classmethod
    def _require_non_blank_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Currency must not be blank.")
        return value

    @field_validator("cost_amount")
    @classmethod
    def _require_finite_cost(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and not value.is_finite():
            raise ValueError("Cost amount must be finite.")
        return value

    @field_validator("timestamp")
    @classmethod
    def _normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must include a timezone.")
        return value.astimezone(UTC)


class CostLogger:
    """Writes validated AI usage records to the configured structured logger."""

    def log_usage(
        self,
        *,
        provider: str,
        model: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        cost_amount: Decimal | None = None,
        currency: str | None = None,
        timestamp: datetime | None = None,
    ) -> AIUsageRecord:
        """Validate, log, and return one AI usage record.

        Unknown token counts and costs remain ``None``; no usage or pricing
        values are estimated.
        """
        record = AIUsageRecord(
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_amount=cost_amount,
            currency=currency,
            timestamp=timestamp if timestamp is not None else datetime.now(UTC),
        )
        logger.info(
            "AI usage recorded",
            extra={
                "extra_fields": {
                    "event": "ai_usage",
                    **record.model_dump(mode="json"),
                }
            },
        )
        return record
