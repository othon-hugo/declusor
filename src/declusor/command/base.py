"""Base command implementations for streaming output, rendered commands, and file transfer operations."""

import contextlib
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

from declusor import config, contract, util

if TYPE_CHECKING:
    from .execute_file import ExecuteFileDTO
    from .upload_file import UploadFileDTO

_BYTES_PER_KIB: Final[int] = 1024
_TRANSFER_UNITS: Final[tuple[str, ...]] = ("KiB", "MiB", "GiB", "TiB")


class BaseStreamCommand(contract.ICommand):
    """Base command for operations streaming binary chunks from client connection to view."""

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Stream response chunks from the remote client and write them to the view.

        Args:
            session: Active session context containing the connection and view.
        """

        with suspend_timeout(session.connection):
            for data in session.connection.read():
                sanitized = util.sanitize_terminal_stream(data)
                if sanitized:
                    session.view.write_binary_data(sanitized)


class BaseRenderedCommand(BaseStreamCommand):
    """Base stream command rendering a single operation opcode and transmitting its payload."""

    def __init__(self, opcode: config.OperationCode, argument: str, /) -> None:
        """Initialize the rendered command with its target opcode and primary argument.

        Args:
            opcode: Operation code supported by the active connection renderer.
            argument: Primary argument passed to the operation renderer.

        Raises:
            TypeError: If ``opcode`` is ``None``.
        """

        if opcode is None:
            raise TypeError("BaseRenderedCommand: 'opcode' cannot be None.")

        super().__init__()
        self._opcode = opcode
        self._argument = argument

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Render and transmit the command payload to the remote client.

        Args:
            session: Active session context containing the connection.
        """

        session.connection.write(self._payload(session))

    def _payload(self, session: contract.SessionContext, /) -> bytes:
        """Render the configured operation into encoded UTF-8 bytes."""

        return render_encoded_command(
            session.connection.renderer,
            self._opcode,
            self._argument,
        )


class BaseFileCommand[T: "ExecuteFileDTO | UploadFileDTO"](BaseStreamCommand):
    """Abstract base class for operations that encode a local file for remote client invocation."""

    type _SupportedOperationCodes = Literal[
        config.OperationCode.EXEC_FILE,
        config.OperationCode.STORE_FILE,
    ]

    def __init__(
        self,
        dto: T,
        /,
        *,
        opcode: "_SupportedOperationCodes",
        max_bytes: int = config.MAX_FILE_READ_BYTES,
    ) -> None:
        """Initialize the base file command.

        Args:
            dto: Validated file transfer DTO carrying ``source_path``.
            opcode: Supported file operation opcode (``EXEC_FILE`` or ``STORE_FILE``).
            max_bytes: Positive maximum local file size in bytes.

        Raises:
            TypeError: If ``dto`` is ``None``.
            ValueError: If ``max_bytes`` is not positive.
        """

        if dto is None:
            raise TypeError("BaseFileCommand: 'dto' cannot be None.")

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        super().__init__()

        self._dto: T = dto
        self._opcode: BaseFileCommand._SupportedOperationCodes = opcode
        self._max_bytes = max_bytes
        self._last_loaded_size: int | None = None

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Encode the local file and send the formatted operation command to the client.

        Args:
            session: Active session context containing the connection.
        """

        session.connection.write(self._payload(session))

    def _operation_arguments(self) -> tuple[str, ...]:
        """Return optional additional arguments to pass to the operation command renderer."""

        return ()

    def _payload(self, session: contract.SessionContext, /) -> bytes:
        """Format the file content into an encoded remote client command.

        Raises:
            config.StorageValidationError: If loading the local file fails.
            config.InvalidOperation: If the client runtime fails to produce a valid command.
        """

        file_bytes = util.load_file(self._dto.source_path, max_bytes=self._max_bytes)
        self._last_loaded_size = len(file_bytes)
        file_b64 = util.convert_to_base64(file_bytes)

        return render_encoded_command(
            session.connection.renderer,
            self._opcode,
            file_b64,
            *self._operation_arguments(),
            error_message="Failed to generate script data for the file operation.",
        )


@contextlib.contextmanager
def suspend_timeout(connection: contract.IConnection, /) -> Generator[None]:
    """Temporarily disable connection timeout and restore it if the connection remains open.

    Teardown suppresses ``ConnectionClosed`` and ``ConnectionError`` so restoring
    the timeout never masks an active exception unwinding out of the block.

    Args:
        connection: Active connection whose timeout is temporarily cleared.
    """

    previous_timeout = connection.timeout

    try:
        connection.timeout = None
        yield
    finally:
        if not connection.is_closed:
            with contextlib.suppress(config.ConnectionClosed, config.ConnectionError):
                connection.timeout = previous_timeout


def render_encoded_command(
    renderer: contract.IOperationRenderer,
    opcode: config.OperationCode,
    *args: str,
    error_message: str | None = None,
) -> bytes:
    """Render an operation command and encode it to UTF-8 bytes, failing fast if unsupported.

    Args:
        renderer: Active implant operation renderer.
        opcode: Operation code to render.
        *args: String arguments forwarded to the renderer.
        error_message: Optional custom failure message.

    Returns:
        UTF-8 encoded command payload bytes.

    Raises:
        config.InvalidOperation: If the renderer rejects or omits the operation.
    """

    rendered = renderer.render_operation_command(opcode, *args)

    if not rendered:
        message = error_message or f"Operation {opcode.name} is not supported by {renderer!r}"
        raise config.InvalidOperation(message)

    return rendered.encode()


def resolve_local_source_path(
    source_path: Path | str,
    /,
    *,
    base_dir: Path | None = None,
    field: str = "source_path",
    command_name: str | None = None,
) -> Path:
    """Validate and resolve a local source file path against an optional base directory.

    Args:
        source_path: Raw local source path string or ``Path``.
        base_dir: Optional directory anchoring relative paths.
        field: Field identifier attached to validation errors.
        command_name: Optional owning command name for error context.

    Returns:
        Canonical resolved ``Path`` to an existing regular file.

    Raises:
        config.CommandValidationError: If the path string is empty, contains null bytes,
            or contains ASCII control characters.
        config.StorageValidationError: If the resolved file does not exist or is not a file.
    """

    raw_text = str(source_path)

    try:
        cleaned = util.validate_safe_path_string(raw_text, label="File path")
    except (TypeError, ValueError) as error:
        raise config.CommandValidationError(
            str(error),
            field=field,
            value=raw_text,
            command_name=command_name,
        ) from error

    return util.resolve_source_path(cleaned, base_dir=base_dir)


def validate_command_path(
    raw_path: str,
    /,
    *,
    field: str,
    label: str = "Path",
    command_name: str | None = None,
) -> str:
    """Validate a command path argument via ``util.validate_safe_path_string``.

    Args:
        raw_path: Raw path argument to validate.
        field: DTO field name attached to raised errors.
        label: Human-readable field prefix for error messages.
        command_name: Optional owning command name for error context.

    Returns:
        Stripped validated path string.

    Raises:
        config.CommandValidationError: If validation fails.
    """

    try:
        return util.validate_safe_path_string(raw_path, label=label)
    except (TypeError, ValueError) as error:
        raise config.CommandValidationError(
            str(error),
            field=field,
            value=raw_path,
            command_name=command_name,
        ) from error


def format_transfer_size(num_bytes: int, /) -> str:
    """Format a byte count, appending a binary unit summary from 1 KiB upward.

    Args:
        num_bytes: Non-negative transfer byte count (clamped at zero if negative).

    Returns:
        Formatted byte size string (e.g. ``"512 bytes"`` or ``"2048 bytes, 2.0 KiB"``).
    """

    clamped = max(0, num_bytes)

    if clamped < _BYTES_PER_KIB:
        return f"{clamped} bytes"

    scaled = float(clamped)
    unit = _TRANSFER_UNITS[0]

    for candidate in _TRANSFER_UNITS:
        scaled /= _BYTES_PER_KIB
        unit = candidate

        if scaled < _BYTES_PER_KIB:
            break

    return f"{clamped} bytes, {scaled:.1f} {unit}"


def validate_command_text(
    raw_text: str,
    /,
    *,
    field: str,
    label: str = "Value",
    command_name: str | None = None,
) -> str:
    """Validate a non-empty command text argument via ``util.validate_non_empty_string``.

    Args:
        raw_text: Raw text argument to validate.
        field: DTO field name attached to raised errors.
        label: Human-readable field prefix for error messages.
        command_name: Optional owning command name for error context.

    Returns:
        Stripped non-empty string.

    Raises:
        config.CommandValidationError: If ``raw_text`` is not a string or is blank.
    """

    try:
        return util.validate_non_empty_string(raw_text, label=label)
    except (TypeError, ValueError) as error:
        raise config.CommandValidationError(
            str(error),
            field=field,
            value=raw_text,
            command_name=command_name,
        ) from error
