"""Domain and infrastructure exception hierarchy."""

from app.core.errors import ErrorCode, is_retryable_code


class AppError(Exception):
    """Base exception for all controlled backend errors."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        retryable: bool | None = None,
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = is_retryable_code(code) if retryable is None else retryable
        self.detail = detail


class ValidationError(AppError):
    """Raised when input data fails validation."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(ErrorCode.VALIDATION_ERROR, message, retryable=False, detail=detail)


class ConfigurationError(AppError):
    """Raised when required configuration or secrets are missing."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(ErrorCode.INTERNAL_ERROR, message, retryable=False, detail=detail)


class ResourceNotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(ErrorCode.RESOURCE_NOT_FOUND, message, retryable=False, detail=detail)


class ResourceConflictError(AppError):
    """Raised on booking or state conflicts."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(ErrorCode.RESOURCE_CONFLICT, message, retryable=False, detail=detail)


class ExternalServiceUnavailableError(AppError):
    """Raised when an external provider (Calendar, LiveKit, MCP) is unavailable."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(
            ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE, message, retryable=True, detail=detail
        )


class ExternalServiceTimeoutError(AppError):
    """Raised when an external provider times out."""

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(ErrorCode.EXTERNAL_SERVICE_TIMEOUT, message, retryable=True, detail=detail)
