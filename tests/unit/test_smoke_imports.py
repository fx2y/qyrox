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
