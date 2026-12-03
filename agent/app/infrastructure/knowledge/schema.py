"""JSON Schema export for the knowledge base authoring workflow.

The schema is generated from the same Pydantic models that validate the file at
startup, so editors and the validation CLI can never drift from the runtime
contract.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.infrastructure.knowledge.models import KnowledgeBase

SCHEMA_ID = "https://socho-bolo-paao.local/schemas/knowledge-base.json"


def knowledge_schema() -> dict[str, Any]:
    """Return the JSON Schema for a complete knowledge base document."""

    schema = KnowledgeBase.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = SCHEMA_ID
    schema["title"] = "Socho Bolo Paao knowledge base"
    schema["description"] = (
        "Structured, human-reviewed business knowledge served by retrieval and "
        "the read-only MCP tools."
    )
    return schema


def schema_json(*, indent: int = 2) -> str:
    """Return the JSON Schema as a UTF-8 friendly JSON string."""

    return json.dumps(knowledge_schema(), indent=indent, ensure_ascii=False) + "\n"


def write_schema(path: str | Path, *, indent: int = 2) -> Path:
    """Write the JSON Schema to `path`, creating parent directories."""

    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(schema_json(indent=indent), encoding="utf-8")
    return target
