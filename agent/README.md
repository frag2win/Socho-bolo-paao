# Socho Bolo Pao — Modular Backend

Modular monolith backend built on Python 3.13+, `uv`, LiveKit Agents 1.8.x, Pydantic v2, SQLite, and Google Calendar.

## Architecture Overview

```text
agent/
├── app/
│   ├── main.py                  # Composition root & CLI entrypoint (`python -m app.main dev|start|console`)
│   ├── core/                    # Config (.env.local / .env), structured logging, error codes, exceptions, lifecycle
│   ├── contracts/               # Shared Pydantic v2 schemas & feature Protocol interfaces
│   ├── dependencies/            # ServiceContainer & prod/test provider factories
│   ├── features/                # Independent domain modules (no cross-feature imports)
│   │   ├── scheduling/          # DefaultSchedulingService + SQLite repo (BEGIN IMMEDIATE, idempotency, reschedule/cancel) + Google Calendar
│   │   ├── knowledge/           # DefaultKnowledgeService + deterministic LexicalRetriever + evidence/fallback
│   │   ├── handoff/             # SQLiteHandoffService + SQLiteHandoffRepository (`handoff_requests`)
│   │   └── mcp/                 # CatalogMcpAdapter + standalone read-only MCP server (`app.features.mcp.server`)
│   ├── voice/                   # LiveKit Agent (`Scheduler`), `VoiceOrchestrator`, `ConversationState`, session lifecycle
│   └── infrastructure/          # SQLite connection/migration manager, Google Calendar client, KB loader/catalog, observability
├── tests/
│   ├── unit/                    # Isolated unit tests (core, scheduling, knowledge, mcp, handoff, voice state)
│   ├── contracts/               # Protocol conformance tests
│   ├── architecture/            # AST checks for circular imports & layer boundaries
│   ├── integration/             # Orchestrator, handoff, voice pipeline, and MCP server integration tests
│   ├── test_slots.py            # Legacy slot unit tests
│   └── test_conversation.py     # LiveKit LLM conversation tests (skipped without credentials)
├── agent.py                     # Backward-compatible entrypoint (`uv run python agent.py dev|start|console`)
└── calendar_client.py           # Backward-compatible Google Calendar facade & OAuth helper
```

## Module Ownership

1. **Yash (Dev 1 — Lead, `feat/voice-orchestrator`):** Backend foundation, shared contracts, `ServiceContainer`, LiveKit `AgentSession` (₹0 stack: Deepgram Nova-3 multi STT + Groq/Gemini Flash LLM + Deepgram Aura TTS), `VoiceOrchestrator`, `ConversationState` (English/Hindi switching, mid-turn corrections, caller verification), and `MCPToolset` composition boundary.
2. **Shubham (Dev 2, `feat/scheduling`):** `DefaultSchedulingService` (`check_availability`, `book_appointment`, `list_bookings`, `reschedule_appointment`, `cancel_appointment`), `RequestContext.is_verified` enforcement, SQLite `BEGIN IMMEDIATE` concurrency protection, and `idempotency_key` deduplication.
3. **Kushal (Dev 3, `feat/knowledge-mcp`):** `DefaultKnowledgeService` (`app/features/knowledge/`) with strict evidence/source returns and `"I don't have that information."` fallback, plus standalone read-only MCP server (`app/features/mcp/server.py`) exposing `get_business_hours`, `get_service_information`, and `get_provider_information`.
4. **Sumit (Dev 4, `feat/handoff-ops`):** `SQLiteHandoffService` & `SQLiteHandoffRepository` (`app/features/handoff/`), KB content & QA, and observability/cost logging (`app/infrastructure/observability/`).

### Architectural Rules
- Features **must not** import other `app.features.*` modules or `app.voice.*`.
- `VoiceOrchestrator` depends only on `app.contracts.*`, `app.core.*`, `app.voice.state`, and `ServiceContainer`.
- All external failures map to `ToolResult(ok=False, error=ToolError(...))` with `ErrorCode`.
- `RequestContext.caller_id` does **not** imply verification; check `ctx.is_verified`.

## Local Setup & Commands

```bash
cd agent
cp .env.example .env.local   # or use .env
uv sync --dev
```

Run the voice agent:
```bash
uv run python -m app.main dev       # Serve LiveKit web UI
uv run python -m app.main console   # Talk in terminal
uv run python -m app.main start     # Production entrypoint
```

Run the standalone MCP server (optional, requires `mcp` package):
```bash
uv run python -m app.features.mcp.server
uv run python -m app.features.mcp.server --transport streamable-http --port 8765
```

Run tests and quality checks:
```bash
uv run pytest tests/unit tests/contracts tests/architecture tests/integration --ignore=tests/integration/test_mcp_server.py -v
uv run ruff check .
uv run ruff format --check .
```
