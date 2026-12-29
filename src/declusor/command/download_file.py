"""Remote file download command, response decoding, and parameter validation DTO."""

import contextlib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from declusor import config, contract, util

from .base import BaseRenderedCommand, format_transfer_size, suspend_timeout, validate_command_path

_ENVELOPE_OVERHEAD_BYTES: Final[int] = 1024
_COMMAND_NAME: Final[str] = config.OfficialRoute.DOWNLOAD.value
_DEFAULT_READ_ERROR: Final[str] = "Remote file read failed."


@dataclass(frozen=True, init=False)
class DownloadFileDTO:
    """Data transfer object containing validated parameters for remote file download.

    Raises:
        config.CommandValidationError: If paths are empty, contain null bytes, or contain control characters.
        config.StorageValidationError: If the local destination parent directory does not exist
            or resolves to an existing directory.
    """

    source_path: str
    """Validated non-empty remote file path on the target host."""

    destination_path: Path
    """Validated, resolved local destination file path."""

    def __init__(
        self,
        source_path: str,
        destination_path: str | Path | None = None,
        base_dir: Path | None = None,
    ) -> None:
        """Validate remote source path and resolve local destination path."""

        clean_source = validate_command_path(
            source_path,
            field="source_path",
            label="Source path",
            command_name=_COMMAND_NAME,
        )
        clean_dest: str | None = None

        if destination_path is not None:
            clean_dest = validate_command_path(
                str(destination_path),
                field="destination",
                label="Destination path",
                command_name=_COMMAND_NAME,
            )

        fallback_name = util.extract_filename(clean_source)

        try:
            resolved_dest = util.resolve_destination_path(
                clean_dest,
                fallback_name=fallback_name,
                base_dir=base_dir,
            )
        except ValueError as error:
            raise config.CommandValidationError(
                str(error),
                field="source_path",
                value=source_path,
                command_name=_COMMAND_NAME,
            ) from error

        object.__setattr__(self, "source_path", clean_source)
        object.__setattr__(self, "destination_path", resolved_dest)


class DownloadFile(BaseRenderedCommand):
    """Download a remote file from the target host and save it atomically to local storage."""

    def __init__(self, dto: DownloadFileDTO, /, *, max_bytes: int = config.MAX_FILE_READ_BYTES) -> None:
        """Initialize DownloadFile with validated parameters and bounded payload ceiling.

        Args:
            dto: Validated download parameters.
            max_bytes: Positive maximum decoded file size in bytes.

        Raises:
            TypeError: If ``dto`` is ``None``.
            ValueError: If ``max_bytes`` is not positive.
        """

        if dto is None:
            raise TypeError("DownloadFile: 'dto' cannot be None.")

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        super().__init__(config.OperationCode.READ_FILE, dto.source_path)
        self._dto = dto
        self._max_bytes = max_bytes

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Read framed Base64 response, decode payload, and persist it atomically to disk.

        Args:
            session: Active session context containing the connection and view.

        Raises:
            config.CommandError: If response envelope is malformed, oversized, or fails decoding.
        """

        raw_response = self._read_bounded_response(session.connection)

        try:
            is_ok, payload = util.parse_status_envelope(raw_response)
        except ValueError as error:
            raise config.CommandError(str(error), command_name=_COMMAND_NAME) from error

        if not is_ok:
            sanitized_reason = util.sanitize_terminal_text(payload)
            raise config.CommandError(sanitized_reason or _DEFAULT_READ_ERROR, command_name=_COMMAND_NAME)

        decoded_bytes = _decode_strict_base64(payload)
        saved_path = util.save_file(self._dto.destination_path, decoded_bytes, max_bytes=self._max_bytes)

        session.view.write_success(f"Downloaded {self._dto.source_path!r} to {str(saved_path)!r} ({format_transfer_size(len(decoded_bytes))}).")

    def _read_bounded_response(self, connection: contract.IConnection, /) -> bytes:
        """Accumulate response bytes up to the Base64-expanded wire ceiling.

        If the ceiling is exceeded mid-stream, closes the connection so unread
        protocol bytes cannot desynchronize subsequent commands.
        """

        wire_limit = util.encoded_base64_length(self._max_bytes) + _ENVELOPE_OVERHEAD_BYTES
        buffer = bytearray()

        with suspend_timeout(connection):
            for chunk in connection.read():
                if len(buffer) + len(chunk) > wire_limit:
                    with contextlib.suppress(config.ConnectionClosed, config.ConnectionError):
                        connection.close()

                    raise config.CommandError(
                        f"Remote file exceeds maximum download size ({self._max_bytes} bytes).",
                        command_name=_COMMAND_NAME,
                    )

                buffer.extend(chunk)

        return bytes(buffer)


def _decode_strict_base64(encoded: str, /) -> bytes:
    """Strictly decode an ASCII Base64 string into raw file bytes."""

    try:
        return util.convert_base64_to_bytes(encoded, validate=True)
    except ValueError as error:
        raise config.CommandError(f"Failed to decode remote file payload: {error}", command_name=_COMMAND_NAME) from error
