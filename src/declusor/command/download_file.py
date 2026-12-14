"""Remote file download command, response decoding, and parameter validation DTO."""

import base64
import binascii
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from declusor import config, contract, util

from .base import render_encoded_command, suspend_timeout

# [Constants & Invariants]

_ASCII_CONTROL_CHAR_LIMIT: Final[int] = 32
_OK_PREFIX: Final[str] = "OK:"
_ERR_PREFIX: Final[str] = "ERR:"
_ENVELOPE_OVERHEAD_BYTES: Final[int] = 1024
_INVALID_BASENAMES: Final[frozenset[str]] = frozenset({"", ".", ".."})
_COMMAND_NAME: Final[str] = "download"


# [Data Transfer Object]


@dataclass(frozen=True, init=False)
class DownloadFileDTO:
    """Data transfer object containing validated parameters for remote file download.

    Raises:
        config.CommandValidationError: If paths are empty, contain null bytes, or contain control characters.
        config.StorageValidationError: If the local destination parent directory does not exist.
    """

    remote_path: str
    """Validated non-empty remote file path on the target host."""

    destination_path: Path
    """Validated, resolved local destination file path."""

    def __init__(
        self,
        remote_path: str,
        destination_path: str | Path | None = None,
        base_dir: Path | None = None,
    ) -> None:
        """Validate remote source path and resolve local destination path."""

        clean_remote = _validate_path_string(remote_path, field="remote_path")
        remote_basename = _extract_remote_basename(clean_remote)
        resolved_dest = _resolve_local_destination(
            destination_path=destination_path,
            remote_path=remote_path,
            remote_basename=remote_basename,
            base_dir=base_dir,
        )

        object.__setattr__(self, "remote_path", clean_remote)
        object.__setattr__(self, "destination_path", resolved_dest)


# [Command Implementation]


class DownloadFile(contract.ICommand):
    """Download a remote file from the target host and save it atomically to local storage."""

    def __init__(self, dto: DownloadFileDTO, /, *, max_bytes: int = config.MAX_FILE_READ_BYTES) -> None:
        """Initialize DownloadFile with validated parameters and bounded payload ceiling."""

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        self._dto = dto
        self._max_bytes = max_bytes

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Render the READ_FILE operation and transmit it to the remote client."""

        payload = render_encoded_command(
            session.connection.renderer,
            config.OperationCode.READ_FILE,
            self._dto.remote_path,
            error_message="Failed to generate script data for the file download operation.",
        )

        session.connection.write(payload)

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Read framed Base64 response, decode payload, and persist it atomically to disk."""

        raw_response = self._read_bounded_response(session.connection)
        encoded_payload = _parse_response_envelope(raw_response)
        decoded_bytes = _decode_base64_payload(encoded_payload)

        saved_path = util.save_file(self._dto.destination_path, decoded_bytes, max_bytes=self._max_bytes)

        session.view.write_success(f"Downloaded {self._dto.remote_path!r} to {str(saved_path)!r} ({len(decoded_bytes)} bytes).")

    def _read_bounded_response(self, connection: contract.IConnection, /) -> bytes:
        """Accumulate response bytes up to the Base64-expanded wire ceiling."""

        wire_limit = _max_wire_bytes(self._max_bytes)
        buffer = bytearray()

        with suspend_timeout(connection):
            for chunk in connection.read():
                if len(buffer) + len(chunk) > wire_limit:
                    raise config.CommandError(
                        f"Remote file exceeds maximum download size ({self._max_bytes} bytes).",
                        command_name=_COMMAND_NAME,
                    )

                buffer.extend(chunk)

        return bytes(buffer)


# [Internal Validation & Decoding Helpers]


def _validate_path_string(raw_value: str, /, *, field: str) -> str:
    """Validate that a path string is non-empty and free of null bytes or ASCII control characters."""

    cleaned = raw_value.strip()

    if not cleaned:
        label = "Remote path" if field == "remote_path" else "Destination path"
        raise config.CommandValidationError(f"{label} cannot be empty.", field=field, value=raw_value, command_name=_COMMAND_NAME)

    if "\0" in cleaned:
        label = "Remote path" if field == "remote_path" else "Destination path"
        raise config.CommandValidationError(
            f"{label} cannot contain null bytes.",
            field=field,
            value=raw_value,
            command_name=_COMMAND_NAME,
        )

    if any(ord(char) < _ASCII_CONTROL_CHAR_LIMIT for char in cleaned):
        label = "Remote path" if field == "remote_path" else "Destination path"
        raise config.CommandValidationError(
            f"{label} cannot contain control characters or newlines.",
            field=field,
            value=raw_value,
            command_name=_COMMAND_NAME,
        )

    return cleaned


def _extract_remote_basename(remote_path: str, /) -> str:
    """Extract the terminal filename component from a POSIX or Windows remote path."""

    normalized = remote_path.replace("\\", "/")

    return PurePosixPath(normalized).name


def _resolve_local_destination(
    *,
    destination_path: str | Path | None,
    remote_path: str,
    remote_basename: str,
    base_dir: Path | None,
) -> Path:
    """Resolve and validate the local destination file path."""

    if destination_path is None:
        if remote_basename in _INVALID_BASENAMES:
            raise config.CommandValidationError(
                "Cannot derive a valid local filename from remote path.",
                field="remote_path",
                value=remote_path,
                command_name=_COMMAND_NAME,
            )

        anchor = base_dir if base_dir is not None else Path.cwd()
        candidate = anchor / remote_basename
    else:
        clean_dest = _validate_path_string(str(destination_path), field="destination")
        candidate = Path(clean_dest)

        if base_dir is not None and not candidate.is_absolute():
            candidate = base_dir / candidate

        if candidate.exists() and candidate.is_dir():
            if remote_basename in _INVALID_BASENAMES:
                raise config.CommandValidationError(
                    "Cannot derive a valid local filename from remote path.",
                    field="remote_path",
                    value=remote_path,
                    command_name=_COMMAND_NAME,
                )

            candidate = candidate / remote_basename

    resolved = candidate.resolve()

    if not resolved.parent.exists() or not resolved.parent.is_dir():
        raise config.StorageValidationError(
            f"parent directory {str(resolved.parent)!r} does not exist",
            path=resolved,
        )

    return resolved


def _max_wire_bytes(max_decoded_bytes: int, /) -> int:
    """Compute the maximum Base64-encoded envelope size corresponding to ``max_decoded_bytes``."""

    return ((max_decoded_bytes + 2) // 3) * 4 + _ENVELOPE_OVERHEAD_BYTES


def _parse_response_envelope(raw_response: bytes, /) -> str:
    """Extract the Base64 payload from an ``OK:<b64>`` response or raise on ``ERR:<reason>``."""

    decoded_text = raw_response.decode("utf-8", errors="replace")
    lines = [line.strip() for line in decoded_text.splitlines() if line.strip()]

    for line in reversed(lines):
        if line.startswith(_OK_PREFIX):
            return line[len(_OK_PREFIX) :]

        if line.startswith(_ERR_PREFIX):
            reason = line[len(_ERR_PREFIX) :].strip() or "Remote file read failed."
            raise config.CommandError(reason, command_name=_COMMAND_NAME)

    raise config.CommandError("Malformed or empty response received from remote client.", command_name=_COMMAND_NAME)


def _decode_base64_payload(encoded: str, /) -> bytes:
    """Strictly decode an ASCII Base64 string into raw file bytes."""

    if not encoded:
        return b""

    try:
        return base64.b64decode(encoded.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as error:
        raise config.CommandError(f"Failed to decode remote file payload: {error}", command_name=_COMMAND_NAME) from error
