# MCP feature (Dev 3)

A standalone **read-only** MCP server that exposes the approved business
knowledge to MCP clients such as LiveKit. It runs as its own process and does not
import the knowledge service, scheduling, handoff, or the voice agent.

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `get_business_hours` | none | business name, timezone, weekly hours, spoken summary |
| `get_service_information` | `service: str \| None` | one service by id/name/alias, or all services |
| `get_provider_information` | `provider: str \| None` | one provider by id/name/role/specialty, or all providers |

All three are registered with `read_only_hint=True` and `idempotent_hint=True`.
There are no write, delete, or booking tools.

Unknown identifiers return `{"found": false, "message": ..., "available_services":
[...]}` (or `available_providers`) instead of raising.

## Run

```bash
cd agent

# stdio (default; use this for LiveKit subprocess integration)
uv run python -m app.features.mcp.server

# streamable HTTP for inspection/deployment
uv run python -m app.features.mcp.server --transport streamable-http --host 127.0.0.1 --port 8765
# endpoint: http://127.0.0.1:8765/mcp

# alternate knowledge base
uv run python -m app.features.mcp.server --kb-path /path/to/kb.json
```

The server uses the MCP Python SDK v2 (`from mcp.server import MCPServer`), which
is pinned by `mcp>=2.2,<3` in `pyproject.toml`. The SDK import is lazy, so
importing `app.features.mcp.server` never starts a server or blocks tests.

For stdio, stdout is reserved for the MCP protocol. Errors are written to stderr.
A missing or invalid KB exits with code `2` before serving.

## Demo

```bash
cd agent
uv run python scripts/demo_mcp_client.py
```

This launches the real stdio subprocess, lists the three tools, and calls each
one, including a structured not-found case.

## Wiring for Yash (Gate C)

LiveKit subprocess (stdio) — recommended:

```python
from livekit.agents import mcp

knowledge_mcp = mcp.MCPToolset(
    id="knowledge-mcp",
    mcp_server=mcp.MCPServerStdio(
        command="uv",
        args=["run", "python", "-m", "app.features.mcp.server"],
    ),
)
```

HTTP alternative:

```python
mcp.MCPToolset(
    id="knowledge-mcp",
    mcp_server=mcp.MCPServerHTTP(
        "http://127.0.0.1:8765/mcp",
        transport_type="streamable_http",
    ),
)
```

Wiring the toolset stays with the voice/integration owner; this module only
guarantees the server and the three tool contracts.

## Tests

```bash
cd agent
uv run pytest tests/unit/test_mcp_tools.py tests/integration/test_mcp_server.py -q
```

Coverage includes the exact tool set, read-only annotations, in-process protocol
calls, a real stdio subprocess round-trip, CLI error handling, and the HTTP
transport option.

## Notes

- The knowledge file lives inside the `app` package
  (`app/infrastructure/knowledge/data/kb.json`), so the existing Dockerfile
  (`COPY app ./app`) already includes it. No Dockerfile change is required.
- `KNOWLEDGE_KB_PATH` overrides the bundled file for demos or alternate content.
- Keep tool handlers pure and side-effect free; retrieval and lookups are
  deterministic and safe to call repeatedly.
