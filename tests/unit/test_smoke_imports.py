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
    import runtime  # noqa: F401


def test_infra_importable() -> None:
    import infra  # noqa: F401


def test_api_importable() -> None:
    import api  # noqa: F401
