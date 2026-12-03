"""Common tool result and error contracts."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, model_validator

from app.core.errors import ErrorCode, is_retryable_code
from app.core.exceptions import AppError


class ToolError(BaseModel):
    """Machine-readable, user-safe error payload."""

    code: ErrorCode
    message: str
    retryable: bool = False


class ToolResult(BaseModel):
    """Consistent success/failure envelope returned by all feature services."""

    ok: bool
    data: dict[str, Any] | None = None
    error: ToolError | None = None

    @model_validator(mode="after")
    def _validate_envelope(self) -> ToolResult:
        if self.ok and self.error is not None:
            raise ValueError("Successful ToolResult cannot include an error.")
        if not self.ok and self.error is None:
            raise ValueError("Failed ToolResult must include an error.")
        return self

    @classmethod
    def success(cls, data: dict[str, Any] | None = None) -> ToolResult:
        """Create a successful ToolResult."""
        return cls(ok=True, data=data or {})

    @classmethod
    def failure(
        cls,
        code: ErrorCode,
        message: str,
        *,
        retryable: bool | None = None,
    ) -> ToolResult:
        """Create a failed ToolResult with a safe message."""
        return cls(
            ok=False,
            error=ToolError(
                code=code,
                message=message,
                retryable=is_retryable_code(code) if retryable is None else retryable,
            ),
        )

    @classmethod
    def from_exception(cls, exc: Exception) -> ToolResult:
        """Convert an exception into a safe ToolResult without leaking stack traces."""
        if isinstance(exc, AppError):
            return cls.failure(exc.code, exc.message, retryable=exc.retryable)
        return cls.failure(
            ErrorCode.INTERNAL_ERROR,
            "An unexpected internal error occurred.",
            retryable=False,
        )
