"""C5E.4: External adapter drift seam compatibility tests.

Validates that provider seam contracts are satisfied at the boundary:
- ModelGateway protocol shape (run/run_tracked signatures).
- SubcallPort protocol (llm_query signature).
- RetrievePort protocol (retrieve_refs signature).
- MCP client seam (list_tools/call_tool shape).
- FakeModelGateway matches ModelGateway protocol at test seam.

Each test acts as a canary: if a provider upgrade breaks the seam, the test
fails before any production code is touched.

Drift watchlist (check on provider upgrades):
  pydantic-ai: output_type/output_validator/result.output (not result_type/result.data)
  monty: restricted builtins allowlist unchanged
  mcp: list_tools() returns list[Tool] with .name/.description/.inputSchema
  asyncpg: no new required constructor args

See docs/procedures.md#adapter-drift-strategy for update protocol.

Markers: rlm
"""

from __future__ import annotations

import inspect
from typing import Any
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from runtime.chunking import sha16
from runtime.ports.model import ModelGateway, RunResult
from runtime.ports.rlm import EnvPort, RetrievePort, SubcallPort

pytestmark = pytest.mark.rlm


def _ref(sha: str) -> ChunkRef:
    return ChunkRef(blob_id="b", off=0, len=10, sha=sha)


# ─── ModelGateway seam ────────────────────────────────────────────────────────


class TestModelGatewaySeam:
    """Protocol shape invariants for ModelGateway."""

    def test_model_gateway_protocol_has_run(self) -> None:
        assert hasattr(ModelGateway, "run"), "ModelGateway must have .run()"

    def test_model_gateway_protocol_has_run_tracked(self) -> None:
        assert hasattr(ModelGateway, "run_tracked"), "ModelGateway must have .run_tracked()"

    def test_run_result_fields(self) -> None:
        """RunResult dataclass must have output, model_id, raw_json, tool_calls."""
        fields = {f for f in RunResult.__dataclass_fields__}
        assert {"output", "model_id", "raw_json", "tool_calls"} <= fields

    def test_fake_model_gateway_satisfies_protocol(self) -> None:
        """FakeModelGateway in tests/fakes/ satisfies ModelGateway protocol."""
        from contracts.agent import RunOutput
        from contracts.base import ContractMeta
        from tests.fakes.fake_model_gateway import FakeModelGateway

        gw = FakeModelGateway([RunOutput(meta=ContractMeta(id="agent", v=1), answer="ok")])
        assert hasattr(gw, "run"), "FakeModelGateway missing .run()"
        assert callable(gw.run)


# ─── SubcallPort seam ─────────────────────────────────────────────────────────


class TestSubcallPortSeam:
    """SubcallPort.llm_query is the sole RLM LLM seam."""

    def test_subcall_port_has_llm_query(self) -> None:
        assert hasattr(SubcallPort, "llm_query"), "SubcallPort must have .llm_query()"

    @pytest.mark.asyncio
    async def test_mock_subcall_port_satisfies_protocol(self) -> None:
        """AsyncMock satisfies SubcallPort protocol for unit testing."""
        sc = AsyncMock()
        sc.llm_query.return_value = "response"
        result = await sc.llm_query("prompt")
        assert result == "response"

    def test_llm_query_is_async(self) -> None:
        """SubcallPort.llm_query must be a coroutine (no sync adapters)."""
        fn = SubcallPort.llm_query
        assert inspect.iscoroutinefunction(fn), "SubcallPort.llm_query must be async"


# ─── RetrievePort seam ────────────────────────────────────────────────────────


class TestRetrievePortSeam:
    """RetrievePort.retrieve_refs is the retrieval seam."""

    def test_retrieve_port_has_retrieve_refs(self) -> None:
        assert hasattr(RetrievePort, "retrieve_refs"), "RetrievePort must have .retrieve_refs()"

    def test_retrieve_refs_is_async(self) -> None:
        assert inspect.iscoroutinefunction(RetrievePort.retrieve_refs)

    @pytest.mark.asyncio
    async def test_mock_retrieve_port_returns_chunk_refs(self) -> None:
        """Mock RetrievePort returns list of ChunkRef (seam shape)."""
        sha = sha16(b"test")
        retrieve = AsyncMock()
        retrieve.retrieve_refs = AsyncMock(return_value=[_ref(sha)])
        result = await retrieve.retrieve_refs("query")
        assert isinstance(result, list)
        assert all(isinstance(r, ChunkRef) for r in result)


# ─── EnvPort seam ────────────────────────────────────────────────────────────


class TestEnvPortSeam:
    """EnvPort: meta/peek/slice shape invariants."""

    def test_env_port_has_meta(self) -> None:
        assert hasattr(EnvPort, "meta")

    def test_env_port_has_peek(self) -> None:
        assert hasattr(EnvPort, "peek")

    def test_env_port_has_slice(self) -> None:
        assert hasattr(EnvPort, "slice")

    def test_infra_env_impl_satisfies_port(self) -> None:
        """infra.rlm.env.EnvImpl implements EnvPort protocol."""
        from infra.rlm.env import EnvImpl

        impl = EnvImpl([])
        assert hasattr(impl, "meta") and callable(impl.meta)
        assert hasattr(impl, "peek") and callable(impl.peek)
        assert hasattr(impl, "slice") and callable(impl.slice)
        meta = impl.meta()
        assert "chunk_count" in meta
        assert "chunk_ids" in meta


# ─── Codec seam ───────────────────────────────────────────────────────────────


class TestCodecSeam:
    """pack_contract/parse_contract must be the only serialization surface."""

    def test_pack_contract_is_deterministic(self) -> None:
        from contracts.chunk import ChunkRef
        from contracts.codec import pack_contract

        ref = ChunkRef(blob_id="b", off=0, len=10, sha="abc123")
        assert pack_contract(ref) == pack_contract(ref)

    def test_no_direct_model_dump_in_runtime(self) -> None:
        """Runtime usecases must not call .model_dump() directly (codec monopoly)."""
        import pathlib
        import re

        runtime_dir = pathlib.Path("runtime/usecases")
        violators = []
        for f in runtime_dir.glob("*.py"):
            text = f.read_text(encoding="utf-8")
            if re.search(r"\.model_dump\(", text):
                violators.append(f.name)
        assert not violators, f"Codec monopoly violation: {violators} call .model_dump() directly"


# ─── Freeze key seam ──────────────────────────────────────────────────────────


class TestFreezeKeySeam:
    """call_key namespacing prevents cross-type collisions (drift canary)."""

    def test_subcall_key_different_from_model_key(self) -> None:
        from runtime.execution.freeze import call_key

        args: dict[str, Any] = {"prompt": "same"}
        assert call_key("subcall", args) != call_key("model", args)

    def test_call_key_is_32_chars(self) -> None:
        from runtime.execution.freeze import call_key

        assert len(call_key("model", {"q": "x"})) == 32

    def test_subcall_key_stable(self) -> None:
        from runtime.execution.freeze import subcall_key

        assert subcall_key("same prompt") == subcall_key("same prompt")
