"""Tests: Err envelope serialization and round-trip."""

import pytest
from pydantic import ValidationError

from contracts.errors import Blame, Err, Kind


def test_err_basic() -> None:
    e = Err(kind=Kind.TOOL, retryable=True, blame=Blame.TOOL, msg="failed")
    assert e.kind == Kind.TOOL
    assert e.retryable is True
    assert e.data is None


def test_err_with_data() -> None:
    e = Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="oops", data={"code": 42})
    assert e.data == {"code": 42}


def test_err_round_trip() -> None:
    e = Err(kind=Kind.MODEL, retryable=True, blame=Blame.MODEL, msg="bad output")
    dumped = e.model_dump()
    e2 = Err.model_validate(dumped)
    assert e == e2


def test_err_extra_forbids() -> None:
    with pytest.raises(ValidationError):
        Err.model_validate(
            {
                "kind": Kind.UNKNOWN,
                "retryable": False,
                "blame": Blame.SYS,
                "msg": "x",
                "extra_field": "bad",
            }
        )


def test_err_frozen() -> None:
    e = Err(kind=Kind.VALIDATION, retryable=False, blame=Blame.USER, msg="bad input")
    with pytest.raises(ValidationError):
        e.msg = "mutated"  # type: ignore[misc]
