"""Demo: run deterministic knowledge retrieval against the bundled seed KB."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.contracts.context import RequestContext  # noqa: E402
from app.contracts.knowledge import KnowledgeQueryRequest  # noqa: E402
from app.features.knowledge.default import build_knowledge_service  # noqa: E402

DEMO_QUERIES = [
    "what are your hours on sunday",
    "how much is a dental checkup",
    "do you have parking",
    "who is dr sharma",
    "what is your cancellation policy",
    "do you treat unicorns",
]


def main() -> int:
    service = build_knowledge_service()
    ctx = RequestContext(request_id="demo-knowledge")

    print(f"Knowledge available: {service.is_available} (min score {service.min_score})")
    if not service.is_available:
        print("Set KNOWLEDGE_KB_PATH to a valid kb.json file.")
        return 1

    for query in DEMO_QUERIES:
        result = service.search(ctx, KnowledgeQueryRequest(query=query))
        print(f"\nQ: {query}")
        if not result.ok:
            print(f"  ERROR: {result.error}")
            continue
        data = result.data or {}
        if not data.get("found"):
            print(f"  ABSTAIN: {data.get('message')}")
            continue
        print(f"  A: {data.get('message')}")
        for chunk in data.get("chunks", []):
            print(f"     [{chunk['score']:.3f}] {chunk['chunk_id']} <- {chunk['source']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
