"""Main package serving as the composition root and CLI entry point."""

from .main import (
    RuntimeDependencies,
    run,
)

__all__ = [
    "RuntimeDependencies",
    "run",
]
