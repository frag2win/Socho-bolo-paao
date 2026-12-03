"""Demo: start the MCP server over stdio and call all three read-only tools."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from mcp import Client, StdioServerParameters  # noqa: E402

AGENT_ROOT = Path(__file__).resolve().parents[1]


async def main() -> int:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.features.mcp.server"],
        cwd=str(AGENT_ROOT),
    )
    async with Client(params) as client:
        listed = await client.list_tools()
        print("Tools:")
        for tool in listed.tools:
            read_only = bool(tool.annotations and tool.annotations.read_only_hint)
            print(f"  - {tool.name} (read_only={read_only})")

        calls = [
            ("get_business_hours", {}),
            ("get_service_information", {"service": "checkup"}),
            ("get_provider_information", {"provider": "Priya Rao"}),
            ("get_service_information", {"service": "root canal"}),
        ]
        for name, arguments in calls:
            result = await client.call_tool(name, arguments)
            print(f"\n{name}({arguments}) -> is_error={result.is_error}")
            payload = result.structured_content
            print(json.dumps(payload, indent=2, ensure_ascii=False)[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
