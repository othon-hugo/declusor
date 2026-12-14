"""Base command implementations for streaming output, rendered commands, and file transfer operations."""

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from declusor import config, contract, util

if TYPE_CHECKING:
    from .execute_file import ExecuteFileDTO
    from .upload_file import UploadFileDTO


@contextlib.contextmanager
def suspend_timeout(connection: contract.IConnection, /) -> Iterator[None]:
    """Temporarily disable connection timeout and restore it if the connection remains open."""

    previous_timeout = connection.timeout

    try:
        connection.timeout = None
        yield
    finally:
        if not connection.is_closed:
            connection.timeout = previous_timeout


def render_encoded_command(
    renderer: contract.IOperationRenderer,
    opcode: config.OperationCode,
    *args: str,
    error_message: str | None = None,
) -> bytes:
    """Render an operation command and encode it to UTF-8 bytes, failing fast if unsupported."""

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
) -> Path:
    """Validate and resolve a local file path against an optional base directory."""

    raw_path = str(source_path).strip()

    if not raw_path:
        raise config.CommandValidationError("File path cannot be empty.", field=field, value=str(source_path))

    if "\0" in raw_path:
        raise config.CommandValidationError("File path cannot contain null bytes.", field=field, value=str(source_path))

    target = Path(raw_path)

    if base_dir is not None and not target.is_absolute():
        target = base_dir / target

    return util.ensure_file_exists(target)


def validate_command_path(
    raw_path: str,
    /,
    *,
    field: str,
    label: str = "Path",
    command_name: str | None = None,
) -> str:
    """Validate a command path argument via ``util.validate_safe_path_string``."""

    try:
        return util.validate_safe_path_string(raw_path, label=label)
    except ValueError as error:
        raise config.CommandValidationError(
            str(error),
            field=field,
            value=raw_path,
            command_name=command_name,
        ) from error


class BaseStreamCommand(contract.ICommand):
    """Base command for operations streaming binary chunks from client connection to view."""

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Stream response chunks from the remote client and write them to the view."""

        with suspend_timeout(session.connection):
            for data in session.connection.read():
                session.view.write_binary_data(data)


class BaseRenderedCommand(BaseStreamCommand):
    """Base stream command rendering a single operation opcode and transmitting its payload."""

    def __init__(self, opcode: config.OperationCode, argument: str, /) -> None:
        """Initialize the rendered command with its target opcode and primary argument."""

        super().__init__()
        self._opcode = opcode
        self._argument = argument

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Render and transmit the command payload to the remote client."""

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

    def __init__(self, dto: T, /, *, opcode: "_SupportedOperationCodes") -> None:
        """Initialize the base file command."""

        super().__init__()

        self._dto: T = dto
        self._opcode: BaseFileCommand._SupportedOperationCodes = opcode

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Encode the local file and send the formatted operation command to the client."""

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

        file_bytes = util.load_file(self._dto.source_path)
        file_b64 = util.convert_to_base64(file_bytes)

        return render_encoded_command(
            session.connection.renderer,
            self._opcode,
            file_b64,
            *self._operation_arguments(),
            error_message="Failed to generate script data for the file operation.",
        )
