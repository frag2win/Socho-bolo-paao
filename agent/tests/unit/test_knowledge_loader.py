"""Unit tests for knowledge base loading and schema validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.infrastructure.knowledge import (
    KnowledgeBaseError,
    load_catalog,
    load_knowledge_base,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "knowledge"
VALID_KB = FIXTURES / "kb.json"


def _raw_kb() -> dict[str, Any]:
    return json.loads(VALID_KB.read_text(encoding="utf-8"))


def _write(tmp_path: Path, payload: Any) -> Path:
    path = tmp_path / "kb.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_loads_valid_knowledge_base():
    knowledge = load_knowledge_base(VALID_KB)

    assert knowledge.business.name == "Fixture Dental Clinic"
    assert len(knowledge.services) == 4
    assert len(knowledge.providers) == 2
    assert knowledge.hours[-1].day == "sunday"
    assert knowledge.hours[-1].closed is True


def test_load_catalog_builds_lookups():
    catalog = load_catalog(VALID_KB)

    assert catalog.service("checkup") is not None
    assert catalog.service("checkup").id == "dental-checkup"  # type: ignore[union-attr]
    assert catalog.provider("priya rao") is not None
    assert catalog.hours_for("sunday").closed is True  # type: ignore[union-attr]
    assert catalog.hours_for("funday") is None


def test_duplicate_service_ids_are_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["services"].append(dict(raw["services"][0]))

    with pytest.raises(KnowledgeBaseError, match="Duplicate service id"):
        load_knowledge_base(_write(tmp_path, raw))


def test_duplicate_provider_ids_are_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["providers"].append(dict(raw["providers"][0]))

    with pytest.raises(KnowledgeBaseError, match="Duplicate provider id"):
        load_knowledge_base(_write(tmp_path, raw))


def test_dangling_provider_reference_is_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["services"][0]["provider_ids"] = ["does-not-exist"]

    with pytest.raises(KnowledgeBaseError, match="unknown provider"):
        load_knowledge_base(_write(tmp_path, raw))


def test_dangling_service_reference_is_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["providers"][0]["service_ids"] = ["does-not-exist"]

    with pytest.raises(KnowledgeBaseError, match="unknown service"):
        load_knowledge_base(_write(tmp_path, raw))


def test_invalid_hours_range_is_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["hours"][0]["open"] = "19:00"
    raw["hours"][0]["close"] = "09:00"

    with pytest.raises(KnowledgeBaseError, match="must be before close"):
        load_knowledge_base(_write(tmp_path, raw))


def test_invalid_day_name_is_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["hours"][0]["day"] = "funday"

    with pytest.raises(KnowledgeBaseError, match="Unknown day"):
        load_knowledge_base(_write(tmp_path, raw))


def test_missing_open_time_is_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["hours"][0].pop("open")

    with pytest.raises(KnowledgeBaseError, match="open and close are required"):
        load_knowledge_base(_write(tmp_path, raw))


def test_unknown_fields_are_rejected(tmp_path: Path):
    raw = _raw_kb()
    raw["business"]["nickname"] = "Nope"

    with pytest.raises(KnowledgeBaseError, match="Extra inputs are not permitted"):
        load_knowledge_base(_write(tmp_path, raw))


def test_missing_file_raises_clear_error(tmp_path: Path):
    with pytest.raises(KnowledgeBaseError, match="not found"):
        load_knowledge_base(tmp_path / "missing.json")


def test_malformed_json_raises_clear_error(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text('{"business": ', encoding="utf-8")

    with pytest.raises(KnowledgeBaseError, match="not valid JSON"):
        load_knowledge_base(path)


def test_bundled_seed_knowledge_base_is_valid():
    """The shipped demo seed must always pass validation."""

    knowledge = load_knowledge_base()
    assert knowledge.business.name
    assert knowledge.services
