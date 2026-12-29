"""Shell socket client connection implementing nonce-delimited streaming protocol."""

from collections import deque
from collections.abc import Callable, Generator, Mapping
from types import MappingProxyType
from typing import Final

from declusor import config, contract, util

_FRAMING_LABEL: Final[str] = "ephemeral_envelope"
_NONCE_WAIT_TIMEOUT_SECONDS: Final[float] = 0.1
_NULL_DELIMITER: Final[bytes] = b"\x00"
_MAX_HANDSHAKE_RESPONSE_BYTES: Final[int] = 65536


class ShellSocketConnection(contract.IConnection):
    """``IConnection`` implementation for a Bash-over-TCP reverse-shell client."""

    DEFAULT_BUFFER_SIZE: Final[int] = 2**8
    """Size of the buffer to use when reading from the socket. Must be > 0."""

    def __init__(
        self,
        transport: contract.ITransport,
        renderer: contract.IOperationRenderer,
        files: contract.IImplantProcessor,
        /,
        *,
        timeout: float | None = config.DEFAULT_CONNECTION_TIMEOUT,
        buffer_size: int = DEFAULT_BUFFER_SIZE,
        fixed_nonce: str | None = None,
        nonce_factory: Callable[[], str] = util.generate_nonce,
    ) -> None:
        """Initialize a new POSIX shell-socket client connection.

        Args:
            transport: Underlying byte-stream transport connected to the remote client.
            renderer: Operation renderer for command syntax formatting.
            files: Implant processor for resolving and loading client libraries and modules.
            timeout: Optional transport I/O timeout in seconds.
            buffer_size: Positive internal read chunk buffer size in bytes.
            fixed_nonce: Optional fixed transaction delimiter nonce.
            nonce_factory: Factory callable generating unique transaction nonces.

        Raises:
            TypeError: If any required collaborator is ``None`` or ``nonce_factory`` is not callable.
            ValueError: If ``buffer_size`` is not positive.
        """

        if transport is None:
            raise TypeError("ShellSocketConnection: 'transport' cannot be None.")

        if renderer is None:
            raise TypeError("ShellSocketConnection: 'renderer' cannot be None.")

        if files is None:
            raise TypeError("ShellSocketConnection: 'files' cannot be None.")

        if not callable(nonce_factory):
            raise TypeError("ShellSocketConnection: 'nonce_factory' must be callable.")

        if isinstance(buffer_size, bool) or not isinstance(buffer_size, int):
            raise TypeError(f"buffer_size must be an integer, got {type(buffer_size).__name__}.")

        if buffer_size <= 0:
            raise ValueError(f"buffer_size must be positive, got {buffer_size}.")

        self._transport = transport
        self._transport.timeout = util.validate_timeout(timeout, allow_zero=True, label="Timeout") if timeout is not None else None

        self._renderer = renderer
        self._files = files
        self._buffer_size = buffer_size
        self._fixed_nonce = fixed_nonce
        self._nonce_factory = nonce_factory
        self._current_nonce = fixed_nonce

        self._nonce_queue: deque[str] = deque()
        self._nonce_ready = util.TaskEvent()
        self._lock = util.TaskLock()

        self._state = contract.ConnectionState.CREATED
        self._read_buffer = bytearray()
        self._pending_strip_newline = False

    @property
    def state(self) -> contract.ConnectionState:
        """Current lifecycle state of the connection."""

        return self._state

    @property
    def renderer(self) -> contract.IOperationRenderer:
        """The connection operation renderer."""

        return self._renderer

    @property
    def peer_address(self) -> str:
        """Remote peer endpoint delegated from the underlying transport."""

        return self._transport.peer_address

    @property
    def local_address(self) -> str:
        """Local bound endpoint delegated from the underlying transport."""

        return self._transport.local_address

    @property
    def metadata(self) -> Mapping[str, str]:
        """Protocol framing and buffer metadata for this connection."""

        return MappingProxyType(
            {
                "Framing": _FRAMING_LABEL,
                "Buffer Size": f"{self._buffer_size} B",
            }
        )

    @property
    def current_nonce(self) -> str | None:
        """The active ephemeral nonce for the current or most recent command."""

        with self._lock:
            return self._current_nonce

    @property
    def timeout(self) -> float | None:
        """Current transport timeout in seconds."""

        return self._transport.timeout

    @timeout.setter
    def timeout(self, value: float | None) -> None:
        """Set the underlying transport timeout."""

        self._transport.timeout = value

    def handshake(self) -> None:
        """Perform the client initialization handshake.

        Raises:
            config.ConnectionError: If connection state disallows handshake.
            config.ConnectionHandshakeError: If transport setup or library sync fails.
        """

        self.ensure_can_handshake()
        self._state = contract.ConnectionState.INITIALIZING

        try:
            self._transport.establish()
        except config.ConnectionError as error:
            self.close()
            raise config.ConnectionHandshakeError("Failed establishing transport session.") from error

        libraries_payload = b"\n".join(self._files.load_all_libraries().values())

        try:
            self.write(libraries_payload)
            received_bytes = 0

            for chunk in self.read():
                received_bytes += len(chunk)

                if received_bytes > _MAX_HANDSHAKE_RESPONSE_BYTES:
                    self.close()
                    raise config.ConnectionHandshakeError("Handshake response exceeded maximum allowed size.")
        except config.ConnectionHandshakeError:
            raise
        except (config.ConnectionClosed, config.ConnectionTimeoutError, config.ConnectionError) as error:
            self.close()
            raise config.ConnectionHandshakeError("Failed waiting for client handshake envelope.") from error

        self._state = contract.ConnectionState.CONNECTED

    def write(self, data: bytes, /, *, nonce: str | None = None) -> None:
        """Send null-free data to the remote client enclosed in an ephemeral transaction envelope.

        Raises:
            ValueError: If ``data`` or the active nonce contains forbidden bytes.
            config.ConnectionClosed: If the underlying transport is closed or disconnects.
            config.ConnectionTimeoutError: If writing times out.
            config.ConnectionError: On general transport write failure.
        """

        self.ensure_can_perform_io()
        util.validate_null_free(data, label="Shell command payload")

        active_nonce = nonce or self._fixed_nonce or self._nonce_factory()
        util.format_ephemeral_delimiter(active_nonce)
        payload = active_nonce.encode("ascii") + _NULL_DELIMITER + data + _NULL_DELIMITER

        try:
            self._transport.write(payload)
        except config.ConnectionClosed:
            self.close()
            raise
        except config.ConnectionTimeoutError:
            if self._transport.is_closed:
                self.close()
            raise
        except config.ConnectionError as error:
            if self._transport.is_closed:
                self.close()
            raise config.ConnectionError(f"Failed to write to connection: {error}") from error

        with self._lock:
            self._nonce_queue.append(active_nonce)
            if self._current_nonce is None:
                self._current_nonce = active_nonce
            self._nonce_ready.set()

    def read(self) -> Generator[bytes, None, None]:
        """Stream response chunks from the client until the ephemeral envelope delimiter."""

        self.ensure_can_perform_io()

        nonce = self._acquire_next_nonce()

        if nonce is None:
            return

        # Compute delimiter directly from the popped local nonce to avoid write/read races.
        delim = util.format_ephemeral_delimiter(nonce)

        while True:
            if self._consume_pending_leading_newline():
                chunk_out, found_delim = self._drain_buffered_output(delim)

                if chunk_out:
                    yield chunk_out

                if found_delim:
                    with self._lock:
                        self._current_nonce = self._nonce_queue[0] if self._nonce_queue else None
                    return

            self._read_buffer.extend(self._read_transport_chunk(nonce))

    def _acquire_next_nonce(self) -> str | None:
        """Wait briefly for a queued command nonce and pop the head element."""

        with self._lock:
            has_nonce = bool(self._nonce_queue)

        if not has_nonce:
            self._nonce_ready.wait(timeout=_NONCE_WAIT_TIMEOUT_SECONDS)
            self.ensure_can_perform_io()

        with self._lock:
            if not self._nonce_queue:
                return None

            nonce = self._nonce_queue.popleft()

            if not self._nonce_queue:
                self._nonce_ready.clear()

            self._current_nonce = nonce

            return nonce

    def _consume_pending_leading_newline(self) -> bool:
        """Strip a trailing newline left over after a split EOF delimiter.

        Returns False only when the buffer holds a lone ``\\r`` and must wait
        for the next byte to distinguish ``\\r\\n`` from bare ``\\r``.
        """

        if not self._pending_strip_newline:
            return True

        buffer = self._read_buffer

        if not buffer:
            return True

        if buffer.startswith(b"\r\n"):
            del buffer[:2]
            self._pending_strip_newline = False
            return True

        if buffer.startswith(b"\n"):
            del buffer[:1]
            self._pending_strip_newline = False
            return True

        if buffer == b"\r":
            return len(buffer) > 1

        self._pending_strip_newline = False
        return True

    def _drain_buffered_output(self, delim: bytes) -> tuple[bytes, bool]:
        """Extract safe output bytes from ``_read_buffer`` and report whether ``delim`` matched."""

        buffer = self._read_buffer
        delim_len = len(delim)
        pos = buffer.find(delim)

        if pos != -1:
            output = bytes(buffer[:pos]) if pos > 0 else b""
            del buffer[: pos + delim_len]
            self._strip_post_delimiter_newline()
            return output, True

        keep_len = delim_len - 1

        if len(buffer) <= keep_len:
            return b"", False

        safe_cutoff = len(buffer) - keep_len
        output = bytes(buffer[:safe_cutoff])
        del buffer[:safe_cutoff]

        return output, False

    def _strip_post_delimiter_newline(self) -> None:
        """Consume the newline immediately following an EOF delimiter, or defer if split."""

        buffer = self._read_buffer

        if buffer.startswith(b"\r\n"):
            del buffer[:2]
        elif buffer.startswith(b"\n"):
            del buffer[:1]
        else:
            self._pending_strip_newline = True

    def _read_transport_chunk(self, nonce: str) -> bytes:
        """Read one chunk from the transport, restoring ``nonce`` on timeout."""

        try:
            chunk = self._transport.read(self._buffer_size)
        except config.ConnectionTimeoutError:
            with self._lock:
                self._nonce_queue.appendleft(nonce)
                self._current_nonce = nonce
                self._nonce_ready.set()
            raise
        except config.ConnectionClosed:
            self.close()
            raise
        except config.ConnectionError as error:
            self.close()
            raise config.ConnectionClosed(f"Connection interrupted during read: {error}") from error

        if not chunk:
            self.close()
            raise config.ConnectionClosed("Connection closed by client during response stream.")

        return chunk

    def close(self) -> None:
        """Close the underlying transport and clear buffered state idempotently."""

        if self.is_closed:
            return

        self._state = contract.ConnectionState.CLOSED

        with self._lock:
            self._nonce_queue.clear()
            self._current_nonce = None
            self._nonce_ready.set()

        self._read_buffer.clear()
        self._pending_strip_newline = False
        self._transport.close()
