"""Remote file upload command and parameter validation DTO."""

from dataclasses import dataclass
from pathlib import Path
from typing import Final

from declusor import config, contract, util

from .base import BaseFileCommand, resolve_local_source_path, suspend_timeout, validate_command_path

_MAX_INSPECTED_RESPONSE_BYTES: Final[int] = 8192
_REMOTE_ERROR_MARKERS: Final[tuple[str, ...]] = (
    "[py_socket error]",
    "[shell_socket error]",
    "ERR:",
)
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
        self._uploaded_size: int | None = None

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Stream remote upload response, fail on remote error markers, and confirm transferred size."""

        captured = bytearray()

        with suspend_timeout(session.connection):
            for data in session.connection.read():
                session.view.write_binary_data(data)

                if len(captured) < _MAX_INSPECTED_RESPONSE_BYTES:
                    remaining = _MAX_INSPECTED_RESPONSE_BYTES - len(captured)
                    captured.extend(data[:remaining])

        error_detail = _extract_remote_upload_error(bytes(captured))

        if error_detail is not None:
            raise config.CommandError(error_detail, command_name=_UPLOAD_COMMAND_NAME)

        if self._uploaded_size is not None:
            size = self._uploaded_size
        else:
            try:
                size = self._dto.source_path.stat().st_size
            except OSError:
                size = 0

        dest_display = repr(self._dto.destination_path) if self._dto.destination_path else "remote temporary path"
        session.view.write_success(f"Uploaded {self._dto.source_path.name!r} ({size} bytes) to {dest_display}.")

    def _payload(self, session: contract.SessionContext, /) -> bytes:
        """Record source file size and build the encoded upload payload."""

        try:
            self._uploaded_size = self._dto.source_path.stat().st_size
        except OSError:
            self._uploaded_size = None

        return super()._payload(session)

    def _operation_arguments(self) -> tuple[str, ...]:
        """Return destination path if configured for file upload."""

        if self._dto.destination_path:
            return (self._dto.destination_path,)

        return ()


def _extract_remote_upload_error(raw_response: bytes, /) -> str | None:
    """Return a sanitized error message if remote upload output contains a failure marker."""

    if not raw_response:
        return None

    decoded = raw_response.decode("utf-8", errors="replace")

    for line in decoded.splitlines():
        stripped = line.strip()

        for marker in _REMOTE_ERROR_MARKERS:
            if stripped.startswith(marker):
                sanitized = util.sanitize_terminal_text(stripped)
                return sanitized or "Remote file upload failed."

    return None
