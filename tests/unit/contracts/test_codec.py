"""Tests: boundary codecs (parse_contract, pack_contract, safe_parse)."""

import subprocess

import pytest
from pydantic import ValidationError

from contracts.base import ContractModel
from contracts.codec import pack_contract, parse_contract, safe_parse_contract


class _Widget(ContractModel):
    name: str
    count: int


def test_parse_contract_valid() -> None:
    w = parse_contract(_Widget, {"name": "bolt", "count": 5})
    assert w.name == "bolt"
    assert w.count == 5


def test_parse_contract_invalid_raises() -> None:
    with pytest.raises(ValidationError):
        parse_contract(_Widget, {"name": "bolt"})  # missing count


def test_parse_contract_extra_raises() -> None:
    with pytest.raises(ValidationError):
        parse_contract(_Widget, {"name": "bolt", "count": 1, "extra": "bad"})


def test_pack_contract_roundtrip() -> None:
    w = _Widget(name="nut", count=3)
    d = pack_contract(w)
    assert d == {"name": "nut", "count": 3}
    w2 = parse_contract(_Widget, d)
    assert w2 == w


def test_safe_parse_contract_ok() -> None:
    obj, err = safe_parse_contract(_Widget, {"name": "x", "count": 0})
    assert obj is not None
    assert err is None


def test_safe_parse_contract_fail() -> None:
    obj, err = safe_parse_contract(_Widget, {"name": "x"})  # missing count
    assert obj is None
    assert isinstance(err, ValidationError)


def _ast_grep(pattern: str) -> list[str]:
    result = subprocess.run(
        ["ast-grep", "--pattern", pattern, "contracts", "runtime", "infra", "api"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [line for line in result.stdout.splitlines() if line.strip()]


def test_codec_is_only_model_dump_seam() -> None:
    matches = _ast_grep("$X.model_dump($$$ARGS)")
    assert matches == [
        'contracts/codec.py:27:    return obj.model_dump(mode="json")',
        "contracts/codec.py:39:    return model_cls.model_validate(raw).model_dump()",
    ]


def test_codec_is_only_model_validate_seam() -> None:
    matches = _ast_grep("$T.model_validate($$$ARGS)")
    assert matches == [
        "contracts/codec.py:22:    return model_cls.model_validate(raw)",
        "contracts/codec.py:39:    return model_cls.model_validate(raw).model_dump()",
    ]
