"""Unit tests: FakeModelGateway behavior — good output, Err output, call recording."""

import pytest

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from tests.fakes.fake_model_gateway import FakeModelGateway

_META = ContractMeta(id="agent", v=1)


def _inp(text: str = "hello") -> RunInput:
    return RunInput(meta=_META, run_id="run-1", user_text=text)


def _good() -> RunOutput:
    return RunOutput(meta=_META, answer="this is a complete answer")


def _err() -> Err:
    return Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model failed")


async def test_strict_output_good():
    """FakeModelGateway returns RunOutput on success."""
    gw = FakeModelGateway([_good()])
    result = await gw.run(_inp())
    assert isinstance(result, RunOutput)
    assert result.answer == "this is a complete answer"


async def test_strict_output_err():
    """FakeModelGateway returns Err when preset with error output."""
    gw = FakeModelGateway([_err()])
    result = await gw.run(_inp())
    assert isinstance(result, Err)
    assert result.kind == Kind.MODEL


async def test_call_recording():
    """FakeModelGateway records all RunInput calls for assertion."""
    gw = FakeModelGateway([_good(), _good()])
    await gw.run(_inp("first"))
    await gw.run(_inp("second"))
    assert len(gw.calls) == 2
    assert gw.calls[0].user_text == "first"
    assert gw.calls[1].user_text == "second"


async def test_last_output_repeated():
    """FakeModelGateway repeats last output when queue exhausted."""
    gw = FakeModelGateway([_good()])
    r1 = await gw.run(_inp())
    r2 = await gw.run(_inp())  # beyond queue
    assert isinstance(r1, RunOutput)
    assert isinstance(r2, RunOutput)


async def test_fake_requires_outputs():
    """FakeModelGateway raises ValueError on empty preset list."""
    with pytest.raises(ValueError):
        FakeModelGateway([])
