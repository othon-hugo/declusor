"""Custom argument parser subclasses and typed argument definition builders."""

import shlex
import types
from argparse import Action, ArgumentParser, HelpFormatter
from collections.abc import Mapping
from typing import Final, NoReturn, Protocol, Union, get_args, get_origin

from declusor import config

UNION_TYPES: Final = (Union, types.UnionType)

type SupportedType = type[str] | type[int]
"""Primitive types accepted as command-line arguments."""

type ArgumentType = SupportedType | types.UnionType | object
"""Type specification for a command argument, including optional forms."""

type ArgumentDefinitions = Mapping[str, ArgumentType]
"""Mapping of argument names to their expected types."""

type ParsedCommandArguments = dict[str, object]
"""Extracted argument-value pairs resulting from command parsing."""


class _HelpFormatterFactory(Protocol):
    """Protocol for HelpFormatter factory callables."""

    def __call__(self, *, prog: str) -> HelpFormatter: ...


class _CompactHelpFormatter(HelpFormatter):
    """HelpFormatter that prints option metavar/choices once after all aliases."""

    def _format_action_invocation(self, action: Action) -> str:
        """Format option aliases without duplicating metavar for short and long flags."""

        if not action.option_strings or action.nargs == 0:
            return super()._format_action_invocation(action)

        default = self._get_default_metavar_for_optional(action)
        args_string = self._format_args(action, default)

        return f"{', '.join(action.option_strings)} {args_string}"


class Parser(ArgumentParser):
    """Custom argument parser that extends argparse.ArgumentParser."""

    MAX_HELP_POSITION: Final[int] = 64
    """Maximum character offset for aligning option help messages in formatting output."""

    def __init__(self, /, prog: str | None = None, usage: str | None = None, description: str | None = None, add_help: bool = True) -> None:
        """Initialize custom argument parser with customized help formatter."""

        formatter_class = self.get_formatter_class()

        super().__init__(
            prog=prog,
            usage=usage,
            description=description,
            formatter_class=formatter_class,
            add_help=add_help,
        )

    def error(self, message: str) -> NoReturn:
        """Overrides the default ArgumentParser error behavior."""

        raise config.ParserError(message)

    def get_formatter_class(self) -> _HelpFormatterFactory:
        """Subclasses can override this to customize help formatting."""

        return self._default_formatter_factory

    @classmethod
    def _default_formatter_factory(cls, *, prog: str) -> HelpFormatter:
        """Construct a compact HelpFormatter configured with max_help_position."""

        return _CompactHelpFormatter(prog, max_help_position=cls.MAX_HELP_POSITION)


def build_command_parser(definitions: ArgumentDefinitions) -> Parser:
    """Builds and configures a command parser based on argument definitions.

    Args:
        definitions: A mapping of argument names to their expected types.

    Returns:
        A configured Parser instance ready to process input arguments.

    Raises:
        InvalidOperation: If an argument type is not supported.
    """

    parser: Parser = Parser(add_help=False)

    for arg_name, raw_type in definitions.items():
        origin: object = get_origin(raw_type)
        target_type: object = raw_type
        is_optional = False

        if origin in UNION_TYPES:
            all_args: tuple[object, ...] = get_args(raw_type)
            non_none_args: list[object] = [a for a in all_args if a is not type(None)]

            if len(non_none_args) < len(all_args):
                is_optional = True

            if len(non_none_args) == 1:
                target_type = non_none_args[0]

        if target_type is str:
            converter: SupportedType = str
        elif target_type is int:
            converter = int
        else:
            raise config.InvalidOperation(f"Argument type {target_type!r} for {arg_name!r} is not supported.")

        if is_optional:
            parser.add_argument(arg_name, type=converter, nargs="?", default=None)
        else:
            parser.add_argument(arg_name, type=converter)

    return parser


def parse_command_arguments(line: str, definitions: ArgumentDefinitions, allow_unknown: bool = False) -> tuple[ParsedCommandArguments, list[str]]:
    """Parses command arguments from a string based on provided definitions.

    Args:
        line: The command line string to parse.
        definitions: A mapping of argument names to their expected types (str or int).
        allow_unknown: If True, unknown arguments are returned instead of raising an error.

    Returns:
        A tuple containing:
            - dict of parsed arguments
            - list of unknown arguments (if allow_unknown=True)

    Raises:
        InvalidOperation: If an argument type is not supported.
        ParserError: If there is a syntax or parsing error.
    """

    cleaned_line: str = line.strip()

    if not cleaned_line and not definitions:
        return {}, []

    parser: Parser = build_command_parser(definitions)

    try:
        args_list: list[str] = shlex.split(cleaned_line) if cleaned_line else []
    except ValueError as e:
        raise config.ParserError(f"Parsing error: {e}") from e

    unrecognized_args: list[str]

    if allow_unknown:
        namespace, unrecognized_args = parser.parse_known_args(args_list)
    else:
        namespace = parser.parse_args(args_list)
        unrecognized_args = []

    return vars(namespace), unrecognized_args


def parse_status_envelope(
    raw_response: bytes,
    /,
    *,
    ok_prefix: str = "OK:",
    err_prefix: str = "ERR:",
) -> tuple[bool, str]:
    """Parse a line-oriented ``OK:<payload>`` or ``ERR:<reason>`` protocol response.

    Scans non-empty lines from the end so benign preceding output does not mask
    the terminal status envelope.

    Returns:
        ``(True, payload)`` when an ``ok_prefix`` line is matched, or
        ``(False, reason)`` when an ``err_prefix`` line is matched.

    Raises:
        ValueError: If the response is empty or contains no recognized envelope prefix.
    """

    decoded_text = raw_response.decode("utf-8", errors="replace")
    lines = [line.strip() for line in decoded_text.splitlines() if line.strip()]

    for line in reversed(lines):
        if line.startswith(ok_prefix):
            return True, line[len(ok_prefix) :]

        if line.startswith(err_prefix):
            return False, line[len(err_prefix) :].strip()

    raise ValueError("Malformed or empty status envelope.")
