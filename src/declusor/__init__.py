"""Declusor: A modular, extensible reverse-shell framework and payload delivery handler."""

import importlib
from types import ModuleType
from typing import TYPE_CHECKING

from . import (
    app,
    command,
    config,
    contract,
    controller,
    core,
    main,
    presentation,
    sdk,
    transport,
    util,
)

if TYPE_CHECKING:
    from . import testing


def __getattr__(name: str) -> ModuleType:
    """Lazily load optional subpackages such as ``declusor.testing`` on first access."""

    if name == "testing":
        module = importlib.import_module(".testing", __name__)
        globals()[name] = module
        return module

    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "app",
    "command",
    "config",
    "contract",
    "controller",
    "core",
    "main",
    "presentation",
    "sdk",
    "testing",
    "transport",
    "util",
]
