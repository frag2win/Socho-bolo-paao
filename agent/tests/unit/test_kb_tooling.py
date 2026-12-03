"""Tests for the knowledge content-authoring tools (validator, schema, health)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.features.knowledge.authoring import (
    EvalReport,
    QuestionCase,
    evaluate,
    format_stats,
    load_questions,
    starter_knowledge,
    summarize,
)
from app.infrastructure.knowledge import KnowledgeBase
from app.infrastructure.knowledge.schema import knowledge_schema, schema_json

AGENT_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"
EVAL_SET = FIXTURES / "eval.jsonl"
BUNDLED_KB = AGENT_ROOT / "app" / "infrastructure" / "knowledge" / "data" / "kb.json"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=AGENT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_bundled_kb_is_present_and_valid():
    knowledge = KnowledgeBase.model_validate_json(BUNDLED_KB.read_text(encoding="utf-8"))
    stats = summarize(knowledge)

    assert stats.business_name
    assert stats.timezone
    assert stats.services >= 1
    assert stats.total_days >= 1
    assert stats.chunks >= stats.services + stats.providers + stats.policies + stats.faqs


def test_schema_covers_every_top_level_collection():
    schema = knowledge_schema()

    assert schema["$schema"].startswith("https://json-schema.org/")
    assert schema["title"]
    assert schema["additionalProperties"] is False
    properties = schema["properties"]
    assert {
        "version",
        "business",
        "hours",
        "services",
        "providers",
        "policies",
        "faqs",
    } <= set(properties)


def test_schema_json_round_trips():
    parsed = json.loads(schema_json())

    assert parsed == knowledge_schema()


def test_starter_template_is_valid_and_linked():
    knowledge = KnowledgeBase.model_validate(starter_knowledge())
    stats = summarize(knowledge)

    assert stats.services == 1
    assert stats.providers == 1
    assert stats.total_days == 7
    assert stats.warnings == ()

    service = knowledge.services[0]
    provider = knowledge.providers[0]
    assert provider.id in service.provider_ids
    assert service.id in provider.service_ids


def test_summarize_flags_missing_days_and_unlinked_records():
    knowledge = KnowledgeBase.model_validate(
        {
            "business": {"name": "Test Clinic"},
            "hours": [{"day": "monday", "open": "09:00", "close": "17:00"}],
            "services": [
                {
                    "id": "checkup",
                    "name": "Checkup",
                    "description": "A checkup.",
                }
            ],
            "providers": [
                {
                    "id": "dentist",
                    "name": "Dr Test",
                    "role": "Dentist",
                }
            ],
        }
    )

    stats = summarize(knowledge)
    text = format_stats(stats)

    assert stats.open_days == 1
    assert stats.closed_days == 0
    assert any("hours are missing" in warning for warning in stats.warnings)
    assert any("'checkup' is not linked" in warning for warning in stats.warnings)
    assert any("'dentist' is not linked" in warning for warning in stats.warnings)
    assert "Warnings :" in text


def test_load_questions_skips_blank_and_comment_lines(tmp_path: Path):
    path = tmp_path / "questions.jsonl"
    path.write_text(
        "# comment line\n"
        "\n"
        '{"query": "what are your hours", "expected_chunk_id": "hours:all"}\n'
        '{"query": "do you treat unicorns", "expected_chunk_id": null}\n',
        encoding="utf-8",
    )

    cases = load_questions(path)

    assert cases == [
        QuestionCase("what are your hours", "hours:all"),
        QuestionCase("do you treat unicorns", None),
    ]


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        "[]",
        '{"expected_chunk_id": "hours:all"}',
        '{"query": "   "}',
        '{"query": "hours", "expected_chunk_id": 3}',
    ],
)
def test_load_questions_rejects_malformed_lines(tmp_path: Path, line: str):
    path = tmp_path / "bad.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(ValueError):
        load_questions(path)


def test_evaluate_fixture_kb_meets_gate():
    knowledge = KnowledgeBase.model_validate_json(VALID_KB.read_text(encoding="utf-8"))
    report = evaluate(knowledge, load_questions(EVAL_SET))

    assert isinstance(report, EvalReport)
    assert report.total >= 20
    assert report.accuracy >= 0.8
    assert report.false_positives == ()
    assert report.gate_passed is True


def test_evaluate_starter_kb_fails_fixture_gate():
    report = evaluate(
        KnowledgeBase.model_validate(starter_knowledge()),
        load_questions(EVAL_SET),
    )

    assert report.gate_passed is False
    assert report.accuracy < 0.8


def test_validator_cli_accepts_valid_kb():
    result = _run("scripts/validate_kb.py", str(VALID_KB))

    assert result.returncode == 0, result.stderr
    assert "OK: valid knowledge base" in result.stdout
    assert "Services : 4" in result.stdout


def test_validator_cli_reports_invalid_kb(tmp_path: Path):
    path = tmp_path / "invalid.json"
    path.write_text('{"business": {"name": ""}}', encoding="utf-8")

    result = _run("scripts/validate_kb.py", str(path))

    assert result.returncode == 1
    assert "INVALID:" in result.stderr


def test_validator_cli_reports_missing_file(tmp_path: Path):
    result = _run("scripts/validate_kb.py", str(tmp_path / "missing.json"))

    assert result.returncode == 2
    assert "INVALID:" in result.stderr


def test_validator_cli_template_round_trip(tmp_path: Path):
    template = tmp_path / "starter.json"

    generated = _run("scripts/validate_kb.py", "--template", str(template))
    assert generated.returncode == 0, generated.stderr
    assert template.exists()

    validated = _run("scripts/validate_kb.py", str(template))
    assert validated.returncode == 0, validated.stderr
    assert "OK: valid knowledge base" in validated.stdout


def test_validator_cli_refuses_to_overwrite_template(tmp_path: Path):
    template = tmp_path / "existing.json"
    template.write_text("keep me", encoding="utf-8")

    refused = _run("scripts/validate_kb.py", "--template", str(template))
    assert refused.returncode == 1
    assert "Refusing to overwrite" in refused.stderr
    assert template.read_text(encoding="utf-8") == "keep me"

    forced = _run("scripts/validate_kb.py", "--template", str(template), "--force")
    assert forced.returncode == 0, forced.stderr
    assert "Your Business Name" in template.read_text(encoding="utf-8")


def test_validator_cli_prints_schema():
    result = _run("scripts/validate_kb.py", "--schema")

    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert parsed["$id"].endswith("knowledge-base.json")


def test_health_cli_passes_fixture_eval():
    result = _run("scripts/kb_health.py", str(VALID_KB), "--questions", str(EVAL_SET))

    assert result.returncode == 0, result.stderr
    assert "Gate     : PASS" in result.stdout


def test_health_cli_fails_low_quality_kb(tmp_path: Path):
    template = tmp_path / "starter.json"
    _run("scripts/validate_kb.py", "--template", str(template))

    result = _run("scripts/kb_health.py", str(template), "--questions", str(EVAL_SET))

    assert result.returncode == 1
    assert "Gate     : FAIL" in result.stdout


def test_health_cli_json_output():
    result = _run(
        "scripts/kb_health.py",
        str(VALID_KB),
        "--questions",
        str(EVAL_SET),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["stats"]["services"] == 4
    assert payload["eval"]["gate_passed"] is True
