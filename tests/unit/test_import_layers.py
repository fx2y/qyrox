"""Enforce package import-layer rules.

contracts  → imports nobody (pure)
runtime    → imports contracts only
infra      → imports runtime + contracts
api        → imports infra + runtime + contracts

Strategy: grep each package's .py files for forbidden cross-layer imports.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

_LAYERS = {
    "contracts": set(),  # may import nothing from project
    "runtime": {"contracts"},
    "infra": {"runtime", "contracts"},
    "api": {"infra", "runtime", "contracts"},
}

_ALL_PACKAGES = set(_LAYERS.keys())


def _collect_imports(pkg: str) -> list[tuple[str, str]]:
    """Return (file, imported_module) for all project imports in pkg."""
    hits: list[tuple[str, str]] = []
    pkg_path = ROOT / pkg
    for py in pkg_path.rglob("*.py"):
        tree = ast.parse(py.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in _ALL_PACKAGES:
                        hits.append((str(py.relative_to(ROOT)), alias.name))
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in _ALL_PACKAGES:
                    hits.append((str(py.relative_to(ROOT)), node.module))
    return hits


def test_contracts_imports_nobody() -> None:
    imports = _collect_imports("contracts")
    assert imports == [], f"contracts must not import project packages: {imports}"


def test_runtime_imports_only_contracts() -> None:
    allowed = _LAYERS["runtime"]
    violations = [(f, m) for f, m in _collect_imports("runtime") if m.split(".")[0] not in allowed]
    assert violations == [], f"runtime forbidden imports: {violations}"


def test_infra_imports_only_allowed() -> None:
    allowed = _LAYERS["infra"]
    violations = [(f, m) for f, m in _collect_imports("infra") if m.split(".")[0] not in allowed]
    assert violations == [], f"infra forbidden imports: {violations}"


def test_api_imports_only_allowed() -> None:
    allowed = _LAYERS["api"]
    violations = [(f, m) for f, m in _collect_imports("api") if m.split(".")[0] not in allowed]
    assert violations == [], f"api forbidden imports: {violations}"
