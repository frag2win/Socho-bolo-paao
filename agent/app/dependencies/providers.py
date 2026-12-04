"""Factories for building production and test ServiceContainer instances."""

from __future__ import annotations

from app.core.config import Settings
from app.core.lifecycle import LifecycleManager
from app.dependencies.container import ServiceContainer
from app.features.handoff import MockHandoffService, SQLiteHandoffService
from app.features.handoff.repository import SQLiteHandoffRepository
from app.features.knowledge import MockKnowledgeService, build_knowledge_service
from app.features.mcp import MockMcpAdapter, build_mcp_adapter
from app.features.scheduling import (
    DefaultSchedulingService,
    InMemoryCalendarGateway,
    MockSchedulingService,
)
from app.features.scheduling.adapters.google_calendar import GoogleCalendarGateway
from app.features.scheduling.adapters.local_calendar import LocalCalendarGateway
from app.features.scheduling.interfaces import CalendarGateway
from app.features.scheduling.repository import SQLiteSchedulingRepository
from app.infrastructure.calendar.google_calendar import GoogleCalendarClient
from app.infrastructure.database.conversations import SQLiteConversationStore
from app.infrastructure.database.sqlite import SQLiteDatabase


def build_production_container(
    settings: Settings,
    *,
    lifecycle: LifecycleManager | None = None,
    calendar_gateway: CalendarGateway | None = None,
) -> ServiceContainer:
    """Build a ServiceContainer wired for production/local-dev execution."""
    db = SQLiteDatabase(
        settings.database.sqlite_path,
        busy_timeout_ms=settings.database.busy_timeout_ms,
    )
    if lifecycle is not None:
        lifecycle.register(db.close)

    scheduling_repo = SQLiteSchedulingRepository(db)
    scheduling_repo.initialize()

    handoff_repo = SQLiteHandoffRepository(db)
    handoff_repo.initialize()
    handoff_service = SQLiteHandoffService(handoff_repo)

    sat_hours = (
        (settings.calendar.saturday_open_hour, settings.calendar.saturday_close_hour)
        if settings.calendar.saturday_open_hour is not None
        and settings.calendar.saturday_close_hour is not None
        else None
    )
    has_google_creds = bool(
        settings.calendar.token_json.get_secret_value()
        or settings.calendar.token_file.exists()
        or settings.calendar.credentials_file.exists()
    )
    if calendar_gateway is not None:
        gateway = calendar_gateway
    elif has_google_creds or settings.calendar.simulate_timeout:
        gateway = GoogleCalendarGateway(GoogleCalendarClient(settings.calendar))
    else:
        gateway = LocalCalendarGateway(scheduling_repo)
    scheduling_service = DefaultSchedulingService(
        calendar=gateway,
        tz=settings.calendar.tz,
        open_hour=settings.calendar.open_hour,
        close_hour=settings.calendar.close_hour,
        saturday_hours=sat_hours,
        slot_minutes=settings.calendar.slot_minutes,
        repository=scheduling_repo,
    )

    conversation_store = SQLiteConversationStore(db)
    conversation_store.initialize()

    return ServiceContainer(
        scheduling=scheduling_service,
        knowledge=build_knowledge_service(),
        handoff=handoff_service,
        mcp=build_mcp_adapter(enabled=settings.mcp.enabled),
        conversation_store=conversation_store,
    )


def build_test_container(
    settings: Settings | None = None,
    *,
    use_mock_scheduling: bool = False,
) -> ServiceContainer:
    """Build an isolated ServiceContainer using in-memory / mock implementations."""
    cfg = settings or Settings()
    if use_mock_scheduling:
        scheduling_service = MockSchedulingService()
    else:
        db = SQLiteDatabase(":memory:")
        repo = SQLiteSchedulingRepository(db)
        repo.initialize()
        scheduling_service = DefaultSchedulingService(
            calendar=InMemoryCalendarGateway(),
            tz=cfg.calendar.tz,
            open_hour=cfg.calendar.open_hour,
            close_hour=cfg.calendar.close_hour,
            slot_minutes=cfg.calendar.slot_minutes,
            repository=repo,
        )

    return ServiceContainer(
        scheduling=scheduling_service,
        knowledge=MockKnowledgeService(),
        handoff=MockHandoffService(),
        mcp=MockMcpAdapter(),
    )
