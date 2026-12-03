"""Machine-readable error codes and error categorization."""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Canonical error codes across all backend modules."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    AUTHORIZATION_DENIED = "AUTHORIZATION_DENIED"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"
    EXTERNAL_SERVICE_UNAVAILABLE = "EXTERNAL_SERVICE_UNAVAILABLE"
    EXTERNAL_SERVICE_TIMEOUT = "EXTERNAL_SERVICE_TIMEOUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


RETRYABLE_ERROR_CODES: frozenset[ErrorCode] = frozenset(
    {
        ErrorCode.EXTERNAL_SERVICE_UNAVAILABLE,
        ErrorCode.EXTERNAL_SERVICE_TIMEOUT,
    }
)


def is_retryable_code(code: ErrorCode) -> bool:
    """Return True if the error category is safe to retry."""
    return code in RETRYABLE_ERROR_CODES
