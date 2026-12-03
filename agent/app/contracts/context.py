"""Request context and caller verification contracts."""

from typing import Literal

from pydantic import BaseModel, Field

VerificationStatus = Literal["unverified", "verified"]


class RequestContext(BaseModel):
    """Per-request metadata propagated through orchestrator and feature boundaries.

    Presence of `caller_id` does not imply authentication; check `is_verified`.
    """

    request_id: str = Field(min_length=1)
    session_id: str | None = None
    caller_id: str | None = None
    verification_status: VerificationStatus = "unverified"
    locale: str = Field(default="en", min_length=2, max_length=16)

    @property
    def is_verified(self) -> bool:
        """Return True only when caller identity has been explicitly verified."""
        return self.verification_status == "verified"
