# Socho Bolo Pao — Modular Backend Foundation

Modular monolith backend built on Python 3.13+, `uv`, LiveKit Agents 1.8.x, Pydantic v2, SQLite, and Google Calendar.

## Architecture Overview

```text
agent/
├── app/
│   ├── main.py                  # Composition root & CLI entrypoint
│   ├── core/                    # Config, structured logging, error codes, exceptions, lifecycle
│   ├── contracts/               # Shared Pydantic v2 schemas & feature Protocol interfaces
│   ├── dependencies/            # ServiceContainer & prod/test provider factories
│   ├── features/                # Independent domain modules (no cross-feature imports)
│   │   ├── scheduling/          # Appointment scheduling + SQLite repo + Calendar gateway
│   │   ├── knowledge/           # RAG / Knowledge Base interface + mock + unconfigured stub
│   │   ├── handoff/             # Human handoff interface + mock + unconfigured stub
│   │   └── mcp/                 # MCP adapter interface + mock + unconfigured stub
│   ├── voice/                   # LiveKit Agent, VoiceOrchestrator, session lifecycle
│   └── infrastructure/          # SQLite connection/migration manager, Google Calendar client
├── tests/
│   ├── unit/                    # Isolated unit tests
│   ├── contracts/               # Protocol conformance tests
│   ├── architecture/            # AST checks for circular imports & layer boundaries
│   ├── integration/             # Orchestrator integration tests with test container
│   ├── test_slots.py            # Legacy slot unit tests (preserved)
│   └── test_conversation.py     # LiveKit LLM conversation tests (skipped without credentials)
├── agent.py                     # Backward-compatible entrypoint (`uv run python agent.py dev|start|console`)
└── calendar_client.py           # Backward-compatible Google Calendar facade
```

## Module Ownership for Parallel Development

1. **Developer A — Scheduling (`app/features/scheduling/`, `app/infrastructure/calendar/`)**
   - Implements `SchedulingService` (`app/contracts/scheduling.py`).
   - Owns `scheduling_bookings` table and `GoogleCalendarGateway`.
2. **Developer B — Knowledge / RAG (`app/features/knowledge/`)**
   - Implements `KnowledgeService` (`app/contracts/knowledge.py`).
   - Uses `MockKnowledgeService` in orchestrator tests until RAG is wired.
3. **Developer C — Handoff & MCP (`app/features/handoff/`, `app/features/mcp/`)**
   - Implements `HandoffService` (`app/contracts/handoff.py`) and `McpAdapter` (`app/contracts/mcp.py`).

### Architectural Rules
- Features **must not** import other `app.features.*` modules or `app.voice.*`.
- `VoiceOrchestrator` depends only on `app.contracts.*`, `app.core.*`, and `ServiceContainer`.
- All external failures map to `ToolResult(ok=False, error=ToolError(...))` with `ErrorCode`.
- `RequestContext.caller_id` does **not** imply verification; check `ctx.is_verified`.

## Local Setup & Commands

```bash
cd agent
cp .env.example .env.local
uv sync
```

Run the voice agent:
```bash
uv run python agent.py dev       # Serve LiveKit web UI
uv run python agent.py console   # Talk in terminal
uv run python -m app.main start  # Production entrypoint
```

Run tests and quality checks:
```bash
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
```
