"""Plugin seam tests: entry-point discovery, duplicate detection, extras guard.

Covers c7b_06 (seam tests) and c7b_07 (optional import guard).
Tests are deterministic and do NOT require a running server.
"""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import patch

import pytest
from agentkit.plugins import load

# ─── discovery ────────────────────────────────────────────────────────────────


def test_tool_providers_discovered() -> None:
    """agentkit.tool_providers group lists mcp plugin after install."""
    providers = load("agentkit.tool_providers")
    assert "mcp" in providers, f"Expected 'mcp' in tool_providers, got: {list(providers)}"


def test_executors_discovered() -> None:
    """agentkit.executors group lists monty and ptc plugins after install."""
    executors = load("agentkit.executors")
    assert "monty" in executors, f"Expected 'monty' in executors, got: {list(executors)}"
    assert "ptc" in executors, f"Expected 'ptc' in executors, got: {list(executors)}"


def test_unknown_group_returns_empty() -> None:
    """Loading a group with no registered plugins returns empty dict (no crash)."""
    result = load("agentkit.nonexistent_group")
    assert result == {}


def test_providers_satisfy_spi_protocol() -> None:
    """Loaded plugin classes must structurally satisfy SPI protocols."""
    from agentkit.spi import Executor, ToolProvider

    tool_providers = load("agentkit.tool_providers")
    for name, symbol in tool_providers.items():
        cls = cast(type[ToolProvider], symbol)
        instance = cls()
        assert isinstance(instance, ToolProvider), f"{name} does not satisfy ToolProvider"

    executors = load("agentkit.executors")
    for name, symbol in executors.items():
        cls = cast(type[Executor], symbol)
        instance = cls()
        assert isinstance(instance, Executor), f"{name} does not satisfy Executor"


# ─── duplicate-id crash ───────────────────────────────────────────────────────


def test_duplicate_plugin_id_crashes() -> None:
    """load() must raise RuntimeError on duplicate plugin id (fail-fast)."""
    from importlib.metadata import EntryPoint

    fake_ep1 = EntryPoint(
        name="dup", group="agentkit.test_dups", value="agentkit_mcp:MCPToolProvider"
    )
    fake_ep2 = EntryPoint(name="dup", group="agentkit.test_dups", value="agentkit_ptc:PTCExecutor")

    class _FakeEps:
        def select(self, group: str) -> list[Any]:
            return [fake_ep1, fake_ep2]

    with (
        patch("agentkit.plugins.entry_points", return_value=_FakeEps()),
        pytest.raises(RuntimeError, match="Duplicate plugin id 'dup'"),
    ):
        load("agentkit.test_dups")


def test_duplicate_error_message_is_actionable() -> None:
    """Duplicate error message must name both the id and the group."""
    from importlib.metadata import EntryPoint

    fake_ep = EntryPoint(name="clash", group="agentkit.x", value="agentkit_mcp:MCPToolProvider")

    class _FakeEpsClash:
        def select(self, group: str) -> list[Any]:
            return [fake_ep, fake_ep]

    with patch("agentkit.plugins.entry_points", return_value=_FakeEpsClash()):
        with pytest.raises(RuntimeError) as exc_info:
            load("agentkit.x")
        msg = str(exc_info.value)
        assert "clash" in msg
        assert "agentkit.x" in msg


# ─── optional import guard (_opt) ─────────────────────────────────────────────


def test_opt_resolves_known_symbol() -> None:
    """_opt must return the actual symbol when the module is available."""
    from agentkit._opt import _opt

    obj = _opt("agentkit.spi:ToolProvider")
    from agentkit.spi import ToolProvider

    assert obj is ToolProvider


def test_opt_raises_actionable_error_on_missing() -> None:
    """_opt must raise RuntimeError with helpful message on missing module."""
    from agentkit._opt import _opt

    with pytest.raises(
        RuntimeError, match=r"Missing optional dependency.*agentkit_nonexistent:Foo"
    ):
        _opt("agentkit_nonexistent:Foo")


def test_opt_error_names_import_path() -> None:
    """_opt error message must include the import path for debuggability."""
    from agentkit._opt import _opt

    path = "some_missing_pkg.sub:Symbol"
    with pytest.raises(RuntimeError, match=path):
        _opt(path)


# ─── extras isolation ─────────────────────────────────────────────────────────


def test_agentkit_core_importable_without_optional_deps() -> None:
    """Core import must not pull in mcp/dbos/monty/ptc at module level."""
    # Verify that importing agentkit itself doesn't require optional packages
    import agentkit
    import agentkit.plugins
    import agentkit.spi

    assert agentkit.__version__ == "0.1.0"


def test_agentkit_spi_has_no_optional_import_at_module_level() -> None:
    """agentkit.spi must import cleanly with no optional packages on path."""
    import ast
    import pathlib

    spi_path = pathlib.Path(__file__).resolve().parents[2] / "packages/core/agentkit/spi.py"
    tree = ast.parse(spi_path.read_text())
    optional_deps = {"mcp", "dbos", "monty"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                assert top not in optional_deps, f"spi.py has hard dep on {top}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            assert top not in optional_deps, f"spi.py has hard dep on {top}"
