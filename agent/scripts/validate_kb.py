"""Validate a knowledge base file, emit its schema, or create a starter file.

Examples (run from `agent/`):

    uv run python scripts/validate_kb.py
    uv run python scripts/validate_kb.py path/to/kb.json
    uv run python scripts/validate_kb.py --schema
    uv run python scripts/validate_kb.py --write-schema schemas/knowledge-base.json
    uv run python scripts/validate_kb.py --template data/kb.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.features.knowledge.authoring import (  # noqa: E402
    format_stats,
    starter_knowledge,
    summarize,
)
from app.infrastructure.knowledge import (  # noqa: E402
    KnowledgeBaseError,
    default_kb_path,
    load_knowledge_base,
)
from app.infrastructure.knowledge.schema import schema_json, write_schema  # noqa: E402


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate a knowledge base and report content statistics."
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="KB file to validate (default: bundled KB or KNOWLEDGE_KB_PATH).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--schema", action="store_true", help="Print the JSON Schema and exit.")
    mode.add_argument(
        "--write-schema",
        metavar="PATH",
        help="Write the JSON Schema to PATH and exit.",
    )
    mode.add_argument(
        "--template",
        metavar="PATH",
        help="Write a valid starter knowledge base to PATH and exit.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow --template to overwrite an existing file.",
    )
    parser.add_argument("--json", action="store_true", help="Print statistics as JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.schema:
        sys.stdout.write(schema_json())
        return 0

    if args.write_schema:
        try:
            target = write_schema(args.write_schema)
        except OSError as exc:
            print(f"Could not write schema: {exc}", file=sys.stderr)
            return 1
        print(f"Wrote JSON Schema to {target}")
        return 0

    if args.template:
        target = Path(args.template).expanduser()
        if target.exists() and not args.force:
            print(
                f"Refusing to overwrite existing file: {target} (pass --force to replace it).",
                file=sys.stderr,
            )
            return 1
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(starter_knowledge(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"Could not write template: {exc}", file=sys.stderr)
            return 1
        print(f"Wrote starter knowledge base to {target}")
        return 0

    kb_path = Path(args.path).expanduser() if args.path else default_kb_path()
    try:
        knowledge = load_knowledge_base(kb_path)
    except KnowledgeBaseError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1 if kb_path.exists() else 2

    stats = summarize(knowledge)
    if args.json:
        payload = {"path": str(kb_path), "ok": True, "stats": stats.as_dict()}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"OK: valid knowledge base at {kb_path}")
        print(format_stats(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
