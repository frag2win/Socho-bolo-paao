"""Application composition root for the Socho Bolo Pao backend."""

from __future__ import annotations

from livekit import agents

from app.core.config import Settings
from app.core.lifecycle import LifecycleManager
from app.core.logging import configure_logging
from app.dependencies.providers import build_production_container
from app.voice.session import create_agent_server


def run() -> None:
    """Load settings, wire dependencies, and run the LiveKit AgentServer."""
    settings = Settings.from_env()
    configure_logging(
        level=settings.app.log_level,
        structured=settings.observability.structured_logs,
        redact=settings.observability.redact_sensitive,
    )
    settings.validate_production_secrets()

    lifecycle = LifecycleManager()
    services = build_production_container(settings, lifecycle=lifecycle)
    server = create_agent_server(settings, services)
    try:
        agents.cli.run_app(server)
    finally:
        lifecycle.shutdown()


if __name__ == "__main__":
    run()
