"""Shared pytest fixtures for offline unit, contract, and integration tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.contracts.context import RequestContext
from app.core.config import AppSettings, DatabaseSettings, GoogleCalendarSettings, Settings
from app.dependencies.container import ServiceContainer
from app.dependencies.providers import build_test_container
from app.infrastructure.database.sqlite import SQLiteDatabase


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Return isolated test settings using a temporary SQLite database."""
    return Settings(
        app=AppSettings(env="test", log_level="WARNING"),
        calendar=GoogleCalendarSettings(timezone="America/New_York"),
        database=DatabaseSettings(sqlite_path=tmp_path / "test.db"),
    )


@pytest.fixture
def sqlite_db(tmp_path: Path) -> SQLiteDatabase:
    """Return a temporary SQLiteDatabase instance."""
    db = SQLiteDatabase(tmp_path / "unit.db")
    yield db
    db.close()


@pytest.fixture
def unverified_ctx() -> RequestContext:
    """Return an unverified caller RequestContext (even with caller_id set)."""
    return RequestContext(
        request_id="req-unverified-1",
        session_id="sess-1",
        caller_id="+15550100",
        verification_status="unverified",
        locale="en",
    )


@pytest.fixture
def verified_ctx() -> RequestContext:
    """Return a verified caller RequestContext."""
    return RequestContext(
        request_id="req-verified-1",
        session_id="sess-1",
        caller_id="+15550100",
        verification_status="verified",
        locale="en",
    )


@pytest.fixture
def test_container(test_settings: Settings) -> ServiceContainer:
    """Return a ServiceContainer backed by in-memory/mock implementations."""
    return build_test_container(test_settings)
