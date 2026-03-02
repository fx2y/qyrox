"""api — FastAPI app; imports runtime + contracts."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI

app: "FastAPI"


def __getattr__(name: str):
    if name == "app":
        return import_module("api.main").app
    raise AttributeError(name)


__all__ = ["app"]
