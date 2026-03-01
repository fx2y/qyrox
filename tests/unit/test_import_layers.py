"""Enforce package import-layer rules.

contracts  → imports nobody (pure)
runtime    → imports contracts only
infra      → imports runtime + contracts
api        → imports infra + runtime + contracts
agentkit   → imports contracts + runtime (re-export wrapper; no infra/api)

Strategy: grep each package's .py files for forbidden cross-layer imports.
Self-imports (e.g. contracts.* within contracts/) are always allowed.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repo root (qyrox/)

_LAYERS = {
    "contracts": set(),  # pure; imports nobody
    "runtime": {"contracts"},
    "infra": {"runtime", "contracts"},
    "api": {"infra", "runtime", "contracts"},
    # agentkit is the stable public wrapper; imports contracts+runtime only
    "packages": {"contracts", "runtime"},
}

_ALL_PACKAGES = set(_LAYERS.keys())
# Cross-layer check uses these canonical top-level names
_PROJECT_TOPS = {"contracts", "runtime", "infra", "api", "packages", "agentkit"}


def _collect_imports(pkg: str, pkg_top: str) -> list[tuple[str, str]]:
    """Return (file, imported_module) for cross-layer imports in pkg.

    Self-imports (top == pkg_top) are excluded — they are not layer violations.
    Template scaffold files (packages/template/template/) are excluded — they
    are generated output, not agentkit code.
    """
    hits: list[tuple[str, str]] = []
    pkg_path = ROOT / pkg
    if not pkg_path.exists():
        return hits
    # Exclude copier template output tree — these are scaffold files, not agentkit
    _exclude = {ROOT / "packages" / "template" / "template"}
    for py in pkg_path.rglob("*.py"):
        if any(py.is_relative_to(ex) for ex in _exclude):
            continue
        tree = ast.parse(py.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in _PROJECT_TOPS and top != pkg_top:
                        hits.append((str(py.relative_to(ROOT)), alias.name))
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in _PROJECT_TOPS and top != pkg_top:
                    hits.append((str(py.relative_to(ROOT)), node.module))
    return hits


def test_contracts_imports_nobody() -> None:
    imports = _collect_imports("contracts", "contracts")
    assert imports == [], f"contracts must not import project packages: {imports}"


def test_runtime_imports_only_contracts() -> None:
    allowed = _LAYERS["runtime"]
    violations = [
        (f, m) for f, m in _collect_imports("runtime", "runtime")
        if m.split(".")[0] not in allowed
    ]
    assert violations == [], f"runtime forbidden imports: {violations}"


def test_infra_imports_only_allowed() -> None:
    allowed = _LAYERS["infra"]
    violations = [
        (f, m) for f, m in _collect_imports("infra", "infra")
        if m.split(".")[0] not in allowed
    ]
    assert violations == [], f"infra forbidden imports: {violations}"


def test_api_imports_only_allowed() -> None:
    allowed = _LAYERS["api"]
    violations = [
        (f, m) for f, m in _collect_imports("api", "api")
        if m.split(".")[0] not in allowed
    ]
    assert violations == [], f"api forbidden imports: {violations}"


def test_agentkit_imports_only_contracts_and_runtime() -> None:
    """agentkit (packages/core) must not import infra or api — it's a thin wrapper."""
    allowed = _LAYERS["packages"]
    violations = [
        (f, m) for f, m in _collect_imports("packages", "agentkit")
        if m.split(".")[0] not in allowed
    ]
    assert violations == [], f"agentkit wrapper forbidden imports: {violations}"

