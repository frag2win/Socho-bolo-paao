"""Lightweight dependency injection container for backend services."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.contracts.handoff import HandoffService
from app.contracts.knowledge import KnowledgeService
from app.contracts.mcp import McpAdapter
from app.contracts.scheduling import SchedulingService


@dataclass(frozen=True)
class ServiceContainer:
    """Holds interface-typed feature services injected into orchestrators.

    Optional features may be None so a disabled or unavailable feature
    never blocks unrelated backend capabilities.
    """

    scheduling: SchedulingService | None = None
    knowledge: KnowledgeService | None = None
    handoff: HandoffService | None = None
    mcp: McpAdapter | None = None
    conversation_store: Any = None
