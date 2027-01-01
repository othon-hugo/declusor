"""Custom argument parser subclasses, command-line splitters, and typed argument builders."""

import types
from argparse import Action, ArgumentParser, HelpFormatter, RawDescriptionHelpFormatter
from collections.abc import Mapping
from typing import Final, NoReturn, Protocol, Union, get_args, get_origin, get_type_hints

from declusor import config

from .security import sanitize_terminal_text

__all__ = [
    "STATUS_ERR_PREFIX",
    "STATUS_OK_PREFIX",
    "ArgumentDefinitions",
    "ParsedCommandArguments",
    "Parser",
    "build_command_parser",
    "extract_argument_definitions",
    "format_status_error",
    "format_status_ok",
    "parse_command_arguments",
    "parse_status_envelope",
    "split_command_line",
]

STATUS_OK_PREFIX: Final[str] = "OK:"
"""Canonical prefix marking a successful implant operation status envelope."""

STATUS_ERR_PREFIX: Final[str] = "ERR:"
"""Canonical prefix marking a failed implant operation status envelope."""

_UNION_TYPES: Final = (Union, types.UnionType)
_POSITIONAL_ONLY_PREFIX_CHAR: Final[str] = "\uffff"
_COMPACT_HELP_POSITION: Final[int] = 36

type SupportedType = type[str] | type[int]
"""Primitive types accepted as command-line arguments."""

type ArgumentType = SupportedType | types.UnionType | object
"""Type specification for a command argument, including optional forms."""

type ArgumentDefinitions = Mapping[str, ArgumentType]
"""Mapping of argument names to their expected types."""

type ParsedCommandArguments = dict[str, object]
"""Extracted argument-value pairs resulting from command parsing."""


class Parser(ArgumentParser):
    """Custom argument parser that extends ``argparse.ArgumentParser``."""

    MAX_HELP_POSITION: Final[int] = 64
    """Maximum character offset for aligning option help messages in formatting output."""

    def __init__(
        self,
        /,
        prog: str | None = None,
        usage: str | None = None,
        description: str | None = None,
        add_help: bool = True,
        epilog: str | None = None,
        prefix_chars: str = "-",
    ) -> None:
        """Initialize custom argument parser with compact help formatter.

        Args:
            prog: Program name displayed in usage text.
            usage: Explicit usage string override.
            description: Help description shown above options.
            add_help: Whether to register ``-h/--help`` options.
            epilog: Optional footer text displayed after argument help.
            prefix_chars: Characters prefixing optional arguments.
        """

        formatter_class = self.get_formatter_class()

        super().__init__(
            prog=prog,
            usage=usage,
            description=description,
            epilog=epilog,
            formatter_class=formatter_class,
            add_help=add_help,
            prefix_chars=prefix_chars,
            allow_abbrev=False,
        )

    def error(self, message: str) -> NoReturn:
        """Raise ``config.ParserError`` instead of exiting the process.

        Args:
            message: Diagnostic error message from argparse.

        Raises:
            config.ParserError: Always raised with ``message``.
        """

        raise config.ParserError(message)

    def get_formatter_class(self) -> "_HelpFormatterFactory":
        """Return the help formatter factory used by this parser."""

        return self._default_formatter_factory

    @classmethod
    def _default_formatter_factory(cls, *, prog: str) -> HelpFormatter:
        """Construct a compact HelpFormatter preserving description/epilog line breaks."""

        return _CompactHelpFormatter(prog, max_help_position=min(cls.MAX_HELP_POSITION, _COMPACT_HELP_POSITION))


def split_command_line(line: str, /) -> tuple[str, str]:
    """Split a raw interactive input line into ``(route, arg_text)``.

    Args:
        line: Raw command line entered by the operator.

    Returns:
        Tuple containing the command route token and the stripped argument remainder.

    Raises:
        ValueError: If ``line`` is empty or whitespace-only.
    """

    stripped_line = line.strip()

    if not stripped_line:
        raise ValueError("Command line cannot be empty.")

    parts = stripped_line.split(maxsplit=1)

    if not parts:
        raise ValueError("Command line cannot be empty.")

    route = parts[0]
    argument_text = parts[1].strip() if len(parts) > 1 else ""

    return route, argument_text


_ARGUMENT_DEFINITIONS_CACHE: dict[type[object], ArgumentDefinitions] = {}


def extract_argument_definitions(schema: type[object], /) -> ArgumentDefinitions:
    """Resolve and cache type-hint definitions for a TypedDict argument schema.

    Args:
        schema: TypedDict or class carrying annotated command argument fields.

    Returns:
        Cached mapping of argument names to their declared types.
    """

    cached = _ARGUMENT_DEFINITIONS_CACHE.get(schema)

    if cached is not None:
        return cached

    definitions = get_type_hints(schema)
    _ARGUMENT_DEFINITIONS_CACHE[schema] = definitions

    return definitions


def parse_command_arguments(line: str, definitions: ArgumentDefinitions, allow_unknown: bool = False) -> tuple[ParsedCommandArguments, list[str]]:
    """Parse command arguments from a string based on provided definitions.

    Args:
        line: Command argument string to parse.
        definitions: Mapping of argument names to their expected types (``str`` or ``int``).
        allow_unknown: If True, unknown arguments are returned instead of raising an error.

    Returns:
        Tuple containing parsed argument dictionary and list of unknown tokens.

    Raises:
        config.InvalidOperation: If an argument type is not supported.
        config.ParserError: If there is a syntax or parsing error.
    """

    cleaned_line = line.strip()

    if not cleaned_line and not definitions:
        return {}, []

    parser = build_command_parser(definitions)

    try:
        args_list = _tokenize_command_arguments(cleaned_line) if cleaned_line else []
    except ValueError as error:
        raise config.ParserError(f"Parsing error: {error}") from error

    if allow_unknown:
        namespace, unrecognized_args = parser.parse_known_args(args_list)
    else:
        namespace = parser.parse_args(args_list)
        unrecognized_args = []

    return vars(namespace), unrecognized_args


def build_command_parser(definitions: ArgumentDefinitions) -> Parser:
    """Build and configure a command parser based on argument definitions.

    Args:
        definitions: Mapping of argument names to their expected types.

    Returns:
        Configured ``Parser`` instance ready to process input arguments.

    Raises:
        config.InvalidOperation: If an argument type is not supported.
    """

    parser = Parser(add_help=False, prefix_chars=_POSITIONAL_ONLY_PREFIX_CHAR)

    for arg_name, raw_type in definitions.items():
        origin: object = get_origin(raw_type)
        target_type: object = raw_type
        is_optional = False

        if origin in _UNION_TYPES:
            all_args: tuple[object, ...] = get_args(raw_type)
            non_none_args: list[object] = [arg for arg in all_args if arg is not type(None)]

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


def _tokenize_command_arguments(line: str, /) -> list[str]:
    """Tokenize command arguments while preserving literal Windows backslashes.

    Supports POSIX-style single quotes, double quotes (escaping only ``\"`` and
    ``\\``), and unquoted backslash escaping strictly before whitespace or quotes.
    """

    tokens: list[str] = []
    current: list[str] = []
    in_token = False
    quote_char: str | None = None
    index = 0
    length = len(line)

    while index < length:
        char = line[index]

        if quote_char == "'":
            if char == "'":
                quote_char = None
            else:
                current.append(char)
            index += 1
            continue

        if quote_char == '"':
            if char == "\\" and index + 1 < length and line[index + 1] in ('"', "\\"):
                current.append(line[index + 1])
                index += 2
                continue

            if char == '"':
                quote_char = None
            else:
                current.append(char)
            index += 1
            continue

        if char.isspace():
            if in_token:
                tokens.append("".join(current))
                current.clear()
                in_token = False
            index += 1
            continue

        if char in ("'", '"'):
            quote_char = char
            in_token = True
            index += 1
            continue

        if char == "\\" and index + 1 < length and (line[index + 1].isspace() or line[index + 1] in ("'", '"')):
            current.append(line[index + 1])
            in_token = True
            index += 2
            continue

        current.append(char)
        in_token = True
        index += 1

    if quote_char is not None:
        raise ValueError("No closing quotation")

    if in_token:
        tokens.append("".join(current))

    return tokens


def format_status_ok(payload: str = "", /) -> str:
    """Format a canonical ``OK:<payload>`` status envelope line."""

    return f"{STATUS_OK_PREFIX}{payload}"


def format_status_error(reason: str, /) -> str:
    """Format a sanitized canonical ``ERR:<reason>`` status envelope line."""

    cleaned = sanitize_terminal_text(reason).strip() or "operation failed"

    return f"{STATUS_ERR_PREFIX}{cleaned}"


def parse_status_envelope(
    raw_response: bytes,
    /,
    *,
    ok_prefix: str = STATUS_OK_PREFIX,
    err_prefix: str = STATUS_ERR_PREFIX,
) -> tuple[bool, str]:
    """Parse a line-oriented ``OK:<payload>`` or ``ERR:<reason>`` protocol response.

    Scans non-empty lines from the end so benign preceding output does not mask
    the terminal status envelope.

    Args:
        raw_response: Raw UTF-8 response bytes received from the remote implant.
        ok_prefix: Prefix marking a successful response line.
        err_prefix: Prefix marking a failed response line.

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


class _HelpFormatterFactory(Protocol):
    """Protocol for HelpFormatter factory callables."""

    def __call__(self, *, prog: str) -> HelpFormatter: ...


class _CompactHelpFormatter(RawDescriptionHelpFormatter):
    """HelpFormatter that preserves epilog line breaks and prints metavar once after aliases."""

    def _format_action_invocation(self, action: Action) -> str:
        """Format option aliases without duplicating metavar for short and long flags."""

        if not action.option_strings or action.nargs == 0:
            return super()._format_action_invocation(action)

        default = self._get_default_metavar_for_optional(action)
        args_string = self._format_args(action, default)

        return f"{', '.join(action.option_strings)} {args_string}"
