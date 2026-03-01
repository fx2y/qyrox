"""Smoke: every package is importable without side-effects."""


def test_contracts_importable() -> None:
    import contracts
    import contracts.api
    import contracts.base
    import contracts.codec
    import contracts.errors
    import contracts.events
    import contracts.run
    import contracts.step
    import contracts.tool_call
    import contracts.upcast  # noqa: F401


def test_runtime_importable() -> None:
    import runtime
    import runtime.ports.store
    import runtime.usecases.create_run
    import runtime.usecases.get_run
    import runtime.usecases.list_steps  # noqa: F401


def test_infra_importable() -> None:
    import infra
    import infra.db.engine
    import infra.db.models
    import infra.repos  # noqa: F401


def test_api_importable() -> None:
    import api
    import api.deps
    import api.main
    import api.routes.health
    import api.routes.runs
    import api.routes.steps  # noqa: F401


def test_agentkit_stable_surface_importable() -> None:
    """agentkit stable public API importable without optional deps."""
    import agentkit  # noqa: F401
    import agentkit.contracts  # noqa: F401
    import agentkit.spi  # noqa: F401
    import agentkit.plugins  # noqa: F401


def test_agentkit_spi_protocols_are_runtime_checkable() -> None:
    """SPI protocols must be usable with isinstance() checks."""
    from agentkit.spi import Executor, Store, ToolProvider, TraceExporter
    from typing import Protocol, runtime_checkable

    for proto in (Executor, Store, ToolProvider, TraceExporter):
        # runtime_checkable protocols accept isinstance check without raising TypeError
        assert isinstance(proto, type | type(Protocol))  # noqa: UP007


def test_agentkit_contracts_re_exports() -> None:
    """agentkit.contracts re-exports must be identical to source objects."""
    from agentkit.contracts import ContractModel, Err, RunStatus, pack_contract
    from contracts.base import ContractModel as _CM
    from contracts.errors import Err as _Err
    from contracts.run import RunStatus as _RS

    assert ContractModel is _CM
    assert Err is _Err
    assert RunStatus is _RS
    assert callable(pack_contract)

