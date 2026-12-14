"""CLI argument parser abstractions and argument registration contracts."""

import argparse
from collections.abc import Callable, Iterable
from typing import Protocol, TypedDict, runtime_checkable


class ParsedArguments(TypedDict):
    """Base TypedDict for extension-specific parsed options.

    Autonomous implants and transports subclass this to declare their statically
    typed options. Parsers never construct this directly — extensions do via
    ``extract_options()``.
    """


@runtime_checkable
class IArgumentParser(Protocol):
    """Protocol for an argument parser that registers command-line arguments.

    Matches ``argparse.ArgumentParser``, ``util.Parser``, and ``DeclusorParser``
    structurally without multiple-inheritance conflicts.
    """

    def add_argument(
        self,
        *name_or_flags: str,
        action: str | type[argparse.Action] = ...,
        nargs: int | str | None = ...,
        const: object = ...,
        default: object = ...,
        type: Callable[[str], object] = ...,
        choices: Iterable[object] | None = ...,
        required: bool = ...,
        help: str | None = ...,
        metavar: str | tuple[str, ...] | None = ...,
        dest: str | None = ...,
    ) -> object:
        """Register a command-line argument or option."""

        ...
