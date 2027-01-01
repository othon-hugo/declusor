"""Remote file download command, response decoding, and parameter validation DTO."""

import binascii
import contextlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Final

from declusor import config, contract, util

from .base import BaseRenderedCommand, format_transfer_size, suspend_timeout, validate_command_path

_ENVELOPE_OVERHEAD_BYTES: Final[int] = 1024
_COMMAND_NAME: Final[str] = config.OfficialRoute.DOWNLOAD.value
_DEFAULT_READ_ERROR: Final[str] = "Remote file read failed."
_OK_PREFIX_BYTES: Final[bytes] = util.STATUS_OK_PREFIX.encode("ascii")
_ERR_PREFIX_BYTES: Final[bytes] = util.STATUS_ERR_PREFIX.encode("ascii")
_ATOMIC_TEMP_PREFIX: Final[str] = ".declusor_tmp_"
_BASE64_QUANTUM: Final[int] = 4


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
        """Stream and decode Base64 response directly into an atomic sibling temporary file.

        Args:
            session: Active session context containing the connection and view.

        Raises:
            config.CommandError: If response envelope is malformed, oversized, or fails decoding.
        """

        wire_limit = util.encoded_base64_length(self._max_bytes) + _ENVELOPE_OVERHEAD_BYTES
        dest = self._dto.destination_path
        fd, temp_name = tempfile.mkstemp(prefix=_ATOMIC_TEMP_PREFIX, dir=dest.parent)
        temp_path = Path(temp_name)
        committed = False

        try:
            with os.fdopen(fd, "wb") as handle:
                decoder = _StreamingDownloadDecoder(handle=handle, max_bytes=self._max_bytes)
                wire_bytes = 0

                with suspend_timeout(session.connection):
                    for chunk in session.connection.read():
                        wire_bytes += len(chunk)

                        if wire_bytes > wire_limit:
                            with contextlib.suppress(config.ConnectionClosed, config.ConnectionError):
                                session.connection.close()

                            raise config.CommandError(
                                f"Remote file exceeds maximum download size ({self._max_bytes} bytes).",
                                command_name=_COMMAND_NAME,
                            )

                        decoder.feed(chunk)

                decoded_size = decoder.finish()
                handle.flush()

            if dest.is_symlink():
                raise config.StorageValidationError(f"Destination path {dest!r} cannot be a symlink.", path=dest)

            os.replace(temp_path, dest)
            committed = True
        except OSError as error:
            raise config.StorageValidationError(f"could not write file {dest!r}: {error}", path=dest) from error
        finally:
            if not committed:
                with contextlib.suppress(OSError):
                    temp_path.unlink()

        session.view.write_success(f"Downloaded {self._dto.source_path!r} to {str(dest)!r} ({format_transfer_size(decoded_size)}).")


class _StreamingDownloadDecoder:
    """Incrementally parses ``OK:<base64>`` / ``ERR:<reason>`` lines straight into a file handle."""

    def __init__(self, *, handle: BinaryIO, max_bytes: int) -> None:
        """Initialize the streaming Base64 envelope decoder."""

        self._handle = handle
        self._max_bytes = max_bytes
        self._in_ok_payload = False
        self._prefix_buf = bytearray()
        self._b64_buf = bytearray()
        self._decoded_total = 0
        self._last_status: str | None = None
        self._last_error = ""

    def feed(self, chunk: bytes, /) -> None:
        """Consume an incoming wire chunk without buffering the full payload in memory."""

        if not chunk:
            return

        offset = 0
        length = len(chunk)

        while offset < length:
            offset = self._consume_ok_bytes(chunk, offset) if self._in_ok_payload else self._consume_prefix_bytes(chunk, offset)

    def finish(self) -> int:
        """Finalize any partial trailing line and return total decoded byte count."""

        if self._in_ok_payload:
            self._finalize_ok_line()
        elif self._prefix_buf:
            self._process_prefix_line(bytes(self._prefix_buf))
            self._prefix_buf.clear()

        if self._last_status is None:
            raise config.CommandError("Malformed or empty status envelope.", command_name=_COMMAND_NAME)

        if self._last_status == "err":
            sanitized_reason = util.sanitize_terminal_text(self._last_error)
            raise config.CommandError(sanitized_reason or _DEFAULT_READ_ERROR, command_name=_COMMAND_NAME)

        return self._decoded_total

    def _consume_prefix_bytes(self, chunk: bytes, offset: int) -> int:
        """Scan line prefixes until either ``OK:`` begins streaming or a line completes."""

        newline_pos = chunk.find(b"\n", offset)

        if newline_pos == -1:
            self._prefix_buf.extend(chunk[offset:])
            self._try_enter_ok_streaming()
            return len(chunk)

        self._prefix_buf.extend(chunk[offset:newline_pos])
        self._try_enter_ok_streaming()

        if self._in_ok_payload:
            self._finalize_ok_line()
        else:
            self._process_prefix_line(bytes(self._prefix_buf))
            self._prefix_buf.clear()

        return newline_pos + 1

    def _try_enter_ok_streaming(self) -> None:
        """Switch directly into streaming Base64 mode as soon as ``OK:`` is seen."""

        stripped = self._prefix_buf.lstrip(b" \t\r")

        if stripped.startswith(_OK_PREFIX_BYTES):
            remainder = stripped[len(_OK_PREFIX_BYTES) :]
            self._prefix_buf.clear()
            self._in_ok_payload = True
            self._reset_output_file()
            self._b64_buf.clear()

            if remainder:
                self._append_b64_bytes(bytes(remainder))

    def _consume_ok_bytes(self, chunk: bytes, offset: int) -> int:
        """Decode incoming Base64 bytes up to the next newline boundary."""

        newline_pos = chunk.find(b"\n", offset)

        if newline_pos == -1:
            self._append_b64_bytes(chunk[offset:])
            return len(chunk)

        if newline_pos > offset:
            self._append_b64_bytes(chunk[offset:newline_pos])

        self._finalize_ok_line()
        return newline_pos + 1

    def _append_b64_bytes(self, segment: bytes, /) -> None:
        """Append Base64 bytes ignoring CR and flush complete 4-byte blocks to disk."""

        cleaned = segment.replace(b"\r", b"")

        if not cleaned:
            return

        self._b64_buf.extend(cleaned)

        # Keep at least 4 bytes buffered until line end so trailing padding is validated once.
        if len(self._b64_buf) >= _BASE64_QUANTUM * 2:
            flush_len = ((len(self._b64_buf) // _BASE64_QUANTUM) - 1) * _BASE64_QUANTUM
            block = bytes(self._b64_buf[:flush_len])
            del self._b64_buf[:flush_len]
            self._write_decoded_block(block)

    def _finalize_ok_line(self) -> None:
        """Flush trailing Base64 bytes at end-of-line and record an OK status."""

        tail = bytes(self._b64_buf).rstrip(b" \t\r")
        self._b64_buf.clear()
        self._in_ok_payload = False

        if tail:
            self._write_decoded_block(tail)

        self._last_status = "ok"
        self._last_error = ""

    def _write_decoded_block(self, block: bytes, /) -> None:
        """Decode one strict Base64 segment and enforce ``max_bytes`` before writing to disk."""

        try:
            decoded = binascii.a2b_base64(block, strict_mode=True)
        except (binascii.Error, ValueError) as error:
            raise config.CommandError(f"Failed to decode remote file payload: {error}", command_name=_COMMAND_NAME) from error

        self._decoded_total += len(decoded)

        if self._decoded_total > self._max_bytes:
            raise config.CommandError(
                f"Remote file exceeds maximum download size ({self._max_bytes} bytes).",
                command_name=_COMMAND_NAME,
            )

        self._handle.write(decoded)

    def _process_prefix_line(self, raw_line: bytes, /) -> None:
        """Inspect a non-OK completed line for an ``ERR:<reason>`` status envelope."""

        stripped = raw_line.strip()

        if stripped.startswith(_ERR_PREFIX_BYTES):
            self._last_status = "err"
            self._last_error = stripped[len(_ERR_PREFIX_BYTES) :].decode("utf-8", errors="replace").strip()

    def _reset_output_file(self) -> None:
        """Truncate previously streamed bytes when a later ``OK:`` line supersedes an earlier one."""

        self._handle.seek(0)
        self._handle.truncate(0)
        self._decoded_total = 0
