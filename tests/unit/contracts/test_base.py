"""Tests: ContractModel (frozen+forbid) and ContractMeta."""

import pytest
from pydantic import ValidationError

from contracts.base import ContractMeta, ContractModel


class _Sample(ContractModel):
    x: int
    y: str


def test_contract_model_basic() -> None:
    obj = _Sample(x=1, y="a")
    assert obj.x == 1


def test_contract_model_extra_forbids() -> None:
    with pytest.raises(ValidationError):
        _Sample(x=1, y="a", z="extra")  # type: ignore[call-arg]


def test_contract_model_frozen() -> None:
    obj = _Sample(x=1, y="a")
    with pytest.raises(ValidationError):
        obj.x = 2  # type: ignore[misc]


def test_contract_meta_fields() -> None:
    m = ContractMeta(id="run.input", v=1)
    assert m.id == "run.input"
    assert m.v == 1


def test_contract_meta_extra_forbidden() -> None:
    with pytest.raises(ValidationError):
        ContractMeta.model_validate({"id": "run.input", "v": 1, "extra": "bad"})


def test_contract_meta_frozen() -> None:
    meta = ContractMeta(id="run.input", v=1)
    with pytest.raises(ValidationError):
        meta.id = "other"  # type: ignore[misc]
