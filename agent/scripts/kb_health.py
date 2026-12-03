"""Report knowledge content statistics and optional retrieval quality.

Examples (run from `agent/`):

    uv run python scripts/kb_health.py
    uv run python scripts/kb_health.py path/to/kb.json
    uv run python scripts/kb_health.py path/to/kb.json --questions path/to/eval.jsonl
    uv run python scripts/kb_health.py --json

The question file uses one JSON object per line:

    {"query": "what are your hours on sunday", "expected_chunk_id": "hours:sunday"}
    {"query": "do you treat unicorns", "expected_chunk_id": null}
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
    DEFAULT_MIN_ACCURACY,
    DEFAULT_MIN_SCORE,
    DEFAULT_TOP_K,
    evaluate,
    format_report,
    format_stats,
    load_questions,
    summarize,
)
from app.infrastructure.knowledge import (  # noqa: E402
    KnowledgeBaseError,
    default_kb_path,
    load_knowledge_base,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check knowledge base content and retrieval quality."
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="KB file to inspect (default: bundled KB or KNOWLEDGE_KB_PATH).",
    )
    parser.add_argument(
        "--questions",
        metavar="PATH",
        help="Optional JSON Lines question set used to measure retrieval quality.",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=DEFAULT_MIN_SCORE,
        help=f"Retrieval score threshold (default {DEFAULT_MIN_SCORE}).",
    )
    parser.add_argument(
        "--min-accuracy",
        type=float,
        default=DEFAULT_MIN_ACCURACY,
        help=f"Required top-1 accuracy (default {DEFAULT_MIN_ACCURACY:.0%}).",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=DEFAULT_TOP_K,
        help=f"Chunks retrieved per query (default {DEFAULT_TOP_K}).",
    )
    parser.add_argument("--json", action="store_true", help="Print the report as JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    kb_path = Path(args.path).expanduser() if args.path else default_kb_path()

    try:
        knowledge = load_knowledge_base(kb_path)
    except KnowledgeBaseError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1 if kb_path.exists() else 2

    stats = summarize(knowledge)

    report = None
    if args.questions:
        try:
            cases = load_questions(args.questions)
        except ValueError as exc:
            print(f"INVALID QUESTIONS: {exc}", file=sys.stderr)
            return 1
        if not cases:
            print(f"INVALID QUESTIONS: {args.questions} contains no questions", file=sys.stderr)
            return 1
        report = evaluate(
            knowledge,
            cases,
            top_k=max(1, args.top_k),
            min_score=min(1.0, max(0.0, args.min_score)),
            min_accuracy=min(1.0, max(0.0, args.min_accuracy)),
        )

    if args.json:
        payload = {"path": str(kb_path), "ok": True, "stats": stats.as_dict()}
        if report is not None:
            payload["eval"] = report.as_dict()
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Knowledge base: {kb_path}")
        print(format_stats(stats))
        if report is not None:
            print()
            print(format_report(report))

    if report is not None and not report.gate_passed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
