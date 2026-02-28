"""Tool linter unit tests (spec C3C.1).

Tests lint_tool() and lint_tools() against valid and invalid tool dicts.
No MCP SDK dependency.
"""

from __future__ import annotations

from scripts.lint_tools import lint_tool, lint_tools


class TestLintTool:
    def _good(self, **overrides) -> dict:
        base = {
            "name": "wiki_lookup.search",
            "description": "Search Wikipedia and return ranked results.",
            "inputSchema": {
                "type": "object",
                "properties": {"q": {"type": "string"}},
            },
        }
        base.update(overrides)
        return base

    def test_good_tool_passes(self) -> None:
        assert lint_tool(self._good()) == []

    def test_underscore_name_passes(self) -> None:
        assert lint_tool(self._good(name="wiki_search")) == []

    def test_missing_name_fails(self) -> None:
        errs = lint_tool({"description": "desc", "inputSchema": {}})
        assert any("name" in e for e in errs)

    def test_name_with_space_fails(self) -> None:
        errs = lint_tool(self._good(name="wiki search"))
        assert any("spaces" in e for e in errs)

    def test_name_without_separator_fails(self) -> None:
        errs = lint_tool(self._good(name="wikisearch"))
        assert any("namespace" in e for e in errs)

    def test_missing_description_fails(self) -> None:
        t = self._good()
        del t["description"]
        errs = lint_tool(t)
        assert any("description" in e for e in errs)

    def test_description_too_long_fails(self) -> None:
        errs = lint_tool(self._good(description="x" * 400))
        assert any("too long" in e for e in errs)

    def test_description_399_passes(self) -> None:
        assert lint_tool(self._good(description="x" * 399)) == []

    def test_missing_schema_fails(self) -> None:
        t = self._good()
        t["inputSchema"] = None
        errs = lint_tool(t)
        assert any("inputSchema" in e for e in errs)

    def test_property_without_type_fails(self) -> None:
        t = self._good()
        t["inputSchema"] = {"type": "object", "properties": {"q": {"description": "no type here"}}}
        errs = lint_tool(t)
        assert any("type" in e for e in errs)

    def test_empty_schema_passes(self) -> None:
        # No properties = no-arg tool; valid
        assert lint_tool(self._good(inputSchema={})) == []


class TestLintTools:
    def test_all_good(self) -> None:
        tools = [
            {"name": "srv.tool_a", "description": "Does A", "inputSchema": {}},
            {"name": "srv.tool_b", "description": "Does B", "inputSchema": {}},
        ]
        results = lint_tools(tools)
        assert all(v == [] for v in results.values())

    def test_mixed(self) -> None:
        tools = [
            {"name": "good_tool", "description": "OK", "inputSchema": {}},
            {"name": "bad", "description": "x" * 500, "inputSchema": {}},
        ]
        results = lint_tools(tools)
        assert results["good_tool"] == []
        assert results["bad"] != []
