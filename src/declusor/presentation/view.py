"""Terminal view implementations and thread-safe console output formatters."""

import io
import os
import sys
from typing import BinaryIO, Final, Protocol, TextIO, cast, runtime_checkable

from declusor import contract, util

_ERROR_PREFIX: Final[str] = "error: "
_WARNING_PREFIX: Final[str] = "warning: "
_INFO_PREFIX: Final[str] = "info: "
_SUCCESS_PREFIX: Final[str] = "success: "
_ANSI_RED: Final[str] = "\033[31m"
_ANSI_YELLOW: Final[str] = "\033[33m"
_ANSI_CYAN: Final[str] = "\033[36m"
_ANSI_GREEN: Final[str] = "\033[32m"
_ANSI_RESET: Final[str] = "\033[0m"
_ANSI_CLEAR_SCREEN: Final[str] = "\033[2J\033[H"
_NO_COLOR_ENV_VAR: Final[str] = "NO_COLOR"
_TERM_ENV_VAR: Final[str] = "TERM"
_DUMB_TERM_VALUE: Final[str] = "dumb"


class TerminalView(contract.IView):
    """Thread-safe terminal presentation view rendering messages to stdout and stderr."""

    def __init__(
        self,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        buffer: BinaryIO | None = None,
    ) -> None:
        """Initialize terminal view with optional standard output, standard error, and binary streams.

        Args:
            stdout: Optional text stream for informational messages (defaults to ``sys.stdout``).
            stderr: Optional text stream for warnings and errors (defaults to ``sys.stderr``).
            buffer: Optional binary stream for raw payload output.
        """

        self._lock = util.TaskLock()
        self._stdout: TextIO = stdout if stdout is not None else sys.stdout
        self._stderr: TextIO = stderr if stderr is not None else sys.stderr
        self._buffer: BinaryIO = self._resolve_binary_buffer(buffer=buffer, stdout=stdout)

    def write_message(self, message: str, /) -> None:
        """Display a plain informational message to standard output."""

        with self._lock:
            self._write_line(self._stdout, message)

    def write_error(self, message: str | BaseException, /) -> None:
        """Display an error message to standard error with 'error: ' prefix."""

        with self._lock:
            prefix = self._format_prefix(self._stderr, _ERROR_PREFIX, _ANSI_RED)
            self._write_line(self._stderr, f"{prefix}{message}")

    def write_warning(self, message: str | BaseException, /) -> None:
        """Display a warning message to standard error with 'warning: ' prefix."""

        with self._lock:
            prefix = self._format_prefix(self._stderr, _WARNING_PREFIX, _ANSI_YELLOW)
            self._write_line(self._stderr, f"{prefix}{message}")

    def write_info(self, message: str, /) -> None:
        """Display an informational notice to standard output with 'info: ' prefix."""

        with self._lock:
            prefix = self._format_prefix(self._stdout, _INFO_PREFIX, _ANSI_CYAN)
            self._write_line(self._stdout, f"{prefix}{message}")

    def write_success(self, message: str, /) -> None:
        """Display a success notice to standard output with 'success: ' prefix."""

        with self._lock:
            prefix = self._format_prefix(self._stdout, _SUCCESS_PREFIX, _ANSI_GREEN)
            self._write_line(self._stdout, f"{prefix}{message}")

    def write_binary_data(self, data: bytes, /) -> None:
        """Write raw binary data to standard output buffer."""

        with self._lock:
            self._buffer.write(data)
            self._buffer.flush()

    def clear(self) -> None:
        """Clear the terminal screen using ANSI escape sequences."""

        with self._lock:
            self._stdout.write(_ANSI_CLEAR_SCREEN)
            self._stdout.flush()

    @staticmethod
    def _write_line(stream: TextIO, text: str) -> None:
        """Write a single newline-terminated line and flush the target stream."""

        stream.write(f"{text}\n")
        stream.flush()

    @staticmethod
    def _supports_color(stream: TextIO) -> bool:
        """Return True when ANSI colors should be emitted for ``stream``."""

        if os.environ.get(_NO_COLOR_ENV_VAR) or os.environ.get(_TERM_ENV_VAR) == _DUMB_TERM_VALUE:
            return False

        try:
            return bool(stream.isatty())
        except (AttributeError, OSError):
            return False

    @classmethod
    def _format_prefix(cls, stream: TextIO, prefix: str, color: str) -> str:
        """Wrap ``prefix`` with ANSI color codes only on color-capable TTY streams."""

        if cls._supports_color(stream):
            return f"{color}{prefix}{_ANSI_RESET}"

        return prefix

    @staticmethod
    def _resolve_binary_buffer(*, buffer: BinaryIO | None, stdout: TextIO | None) -> BinaryIO:
        """Resolve the binary stream backing raw output writes without leaking across streams."""

        if buffer is not None:
            return buffer

        target_stdout = stdout if stdout is not None else sys.stdout

        if isinstance(target_stdout, _BufferedTextStream):
            return target_stdout.buffer

        return cast(BinaryIO, _TextStreamBinaryAdapter(target_stdout))


@runtime_checkable
class _BufferedTextStream(Protocol):
    """Structural protocol for text streams exposing a raw binary ``buffer`` attribute."""

    buffer: BinaryIO


class _TextStreamBinaryAdapter(io.RawIOBase):
    """Adapts a text-only stream (such as ``io.StringIO``) for binary output writes."""

    def __init__(self, stream: TextIO) -> None:
        """Wrap ``stream`` so written bytes decode as UTF-8 text into ``stream.write``."""

        super().__init__()
        self._stream = stream

    def write(self, data: object) -> int:
        """Decode raw bytes as UTF-8 (replacing invalid sequences) and write to the text stream."""

        raw = bytes(memoryview(data))  # type: ignore[arg-type]
        self._stream.write(raw.decode("utf-8", errors="replace"))

        return len(raw)

    def flush(self) -> None:
        """Flush the wrapped text stream."""

        self._stream.flush()
