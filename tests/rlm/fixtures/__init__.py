"""C5D/C5E RLM fixtures: shared helpers for benchmark corpus loading."""

from __future__ import annotations

import pathlib

FIXTURE_DIR = pathlib.Path(__file__).parent
NEEDLE_PHRASE = "THE_ANSWER_IS_42"


def load_bigdoc() -> str:
    return (FIXTURE_DIR / "bigdoc.txt").read_text(encoding="utf-8")


def load_multidoc() -> str:
    return (FIXTURE_DIR / "multidoc.txt").read_text(encoding="utf-8")


def load_needle() -> str:
    return (FIXTURE_DIR / "needle.txt").read_text(encoding="utf-8")
