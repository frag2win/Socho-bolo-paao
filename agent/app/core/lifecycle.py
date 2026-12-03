"""Application startup and shutdown lifecycle hooks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol


class Closeable(Protocol):
    """Resource that can be closed on shutdown."""

    def close(self) -> None: ...


class LifecycleManager:
    """Tracks resources and shutdown callbacks for clean process teardown."""

    def __init__(self) -> None:
        self._callbacks: list[Callable[[], None]] = []

    def register(self, callback: Callable[[], None]) -> None:
        """Register a synchronous shutdown callback."""
        self._callbacks.append(callback)

    def shutdown(self) -> None:
        """Run all registered shutdown callbacks in reverse registration order."""
        for callback in reversed(self._callbacks):
            try:
                callback()
            except Exception:
                # Teardown must be best-effort and never mask earlier failures.
                pass
