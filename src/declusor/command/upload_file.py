"""Remote file upload command and parameter validation DTO."""

import contextlib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from declusor import config, contract, util

from .base import BaseFileCommand, format_transfer_size, resolve_local_source_path, suspend_timeout, validate_command_path

_MAX_UPLOAD_RESPONSE_BYTES: Final[int] = 64 * 1024
_DEFAULT_UPLOAD_ERROR: Final[str] = "Remote file upload failed."
_UPLOAD_COMMAND_NAME: Final[str] = config.OfficialRoute.UPLOAD.value


@dataclass(frozen=True, init=False)
class UploadFileDTO:
    """Data transfer object containing parameters for file upload.

    Raises:
        config.CommandValidationError: If paths are empty, contain null bytes, or contain control characters.
        config.StorageValidationError: If the local file does not exist or is not a regular file.
    """

    source_path: Path
    """Validated, resolved ``Path`` to an existing local file."""

    destination_path: str | None = None
    """Optional remote destination file path."""

    def __init__(
        self,
        source_path: str | Path,
        destination_path: str | None = None,
        base_dir: Path | None = None,
    ) -> None:
        """Validate local source file and remote destination path constraints."""

        validated = resolve_local_source_path(source_path, base_dir=base_dir, field="source_path")
        clean_dest = validate_command_path(destination_path, field="destination", label="Destination path") if destination_path is not None else None

        object.__setattr__(self, "source_path", validated)
        object.__setattr__(self, "destination_path", clean_dest)


class UploadFile(BaseFileCommand[UploadFileDTO]):
    """Upload and store a local file on the remote client without executing it."""

    def __init__(self, dto: UploadFileDTO, /) -> None:
        """Initialize UploadFile with validated parameters."""

        super().__init__(dto, opcode=config.OperationCode.STORE_FILE)

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Consume bounded upload response, parse neutral OK:/ERR: envelope, and confirm transferred size."""

        raw_response = _read_bounded_upload_response(session.connection)

        try:
            is_ok, payload = util.parse_status_envelope(raw_response)
        except ValueError as error:
            raise config.CommandError(str(error), command_name=_UPLOAD_COMMAND_NAME) from error

        if not is_ok:
            sanitized_error = util.sanitize_terminal_text(payload).strip()
            raise config.CommandError(sanitized_error or _DEFAULT_UPLOAD_ERROR, command_name=_UPLOAD_COMMAND_NAME)

        if self._last_loaded_size is not None:
            size = self._last_loaded_size
        else:
            try:
                size = self._dto.source_path.stat().st_size
            except OSError:
                size = 0

        sanitized_remote_path = util.sanitize_terminal_text(payload).strip()

        if self._dto.destination_path:
            dest_display = repr(self._dto.destination_path)
        elif sanitized_remote_path:
            dest_display = repr(sanitized_remote_path)
        else:
            dest_display = "remote temporary path"

        session.view.write_success(f"Uploaded {self._dto.source_path.name!r} ({format_transfer_size(size)}) to {dest_display}.")

    def _operation_arguments(self) -> tuple[str, ...]:
        """Return destination path if configured for file upload."""

        if self._dto.destination_path:
            return (self._dto.destination_path,)

        return ()


def _read_bounded_upload_response(connection: contract.IConnection, /) -> bytes:
    """Read upload status response up to ``_MAX_UPLOAD_RESPONSE_BYTES``, closing on overflow."""

    captured = bytearray()

    with suspend_timeout(connection):
        for data in connection.read():
            if len(captured) + len(data) > _MAX_UPLOAD_RESPONSE_BYTES:
                with contextlib.suppress(config.ConnectionClosed, config.ConnectionError):
                    connection.close()

                raise config.CommandError(
                    f"Remote upload response exceeds maximum limit ({_MAX_UPLOAD_RESPONSE_BYTES} bytes).",
                    command_name=_UPLOAD_COMMAND_NAME,
                )

            captured.extend(data)

    return bytes(captured)
