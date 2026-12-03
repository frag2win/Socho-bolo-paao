"""Architecture boundary tests preventing circular imports and cross-feature coupling."""

from __future__ import annotations

import ast
import importlib
import pkgutil
from pathlib import Path

import app

APP_ROOT = Path(app.__file__).parent
FEATURES = {"scheduling", "knowledge", "handoff", "mcp"}


def _imported_modules(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def test_no_circular_imports_in_app_package():
    for module_info in pkgutil.walk_packages([str(APP_ROOT)], prefix="app."):
        importlib.import_module(module_info.name)


def test_no_cross_feature_private_imports():
    features_dir = APP_ROOT / "features"
    for feature in FEATURES:
        feature_path = features_dir / feature
        other_features = FEATURES - {feature}
        for py_file in feature_path.rglob("*.py"):
            imports = _imported_modules(py_file)
            for mod in imports:
                for other in other_features:
                    assert not mod.startswith(f"app.features.{other}"), (
                        f"{py_file} imports {mod}, violating feature independence"
                    )
                assert not mod.startswith("app.voice"), (
                    f"{py_file} imports {mod}, violating dependency direction"
                )


def test_voice_orchestrator_depends_only_on_contracts_and_container():
    orchestrator_file = APP_ROOT / "voice" / "orchestrator.py"
    imports = _imported_modules(orchestrator_file)
    for mod in imports:
        assert not mod.startswith("app.features"), (
            f"VoiceOrchestrator must not import feature implementation {mod}"
        )
        assert not mod.startswith("app.infrastructure"), (
            f"VoiceOrchestrator must not import infrastructure {mod}"
        )


def test_core_and_contracts_have_no_upward_dependencies():
    for layer in ("core", "contracts"):
        for py_file in (APP_ROOT / layer).rglob("*.py"):
            imports = _imported_modules(py_file)
            for mod in imports:
                for forbidden in (
                    "app.features",
                    "app.infrastructure",
                    "app.voice",
                    "app.dependencies",
                ):
                    assert not mod.startswith(forbidden), (
                        f"{py_file} imports {mod}, violating layered architecture"
                    )
