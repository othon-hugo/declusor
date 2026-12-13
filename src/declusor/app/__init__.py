"""Application flavors package encapsulating target execution runtimes."""

from .terminal import (
    create_terminal_application,
)

__all__ = [
    "create_terminal_application",
]
