"""Shell socket client connection implementing nonce-delimited streaming protocol."""

from collections import deque
from collections.abc import Callable, Generator, Mapping
from types import MappingProxyType
from typing import Final

from declusor import config, contract, util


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
        initial_state: contract.ConnectionState = contract.ConnectionState.CREATED,
        stage1_payload: bytes | None = None,
    ) -> None:
        """Initialize a new POSIX shell-socket client connection.

        Args:
            transport: Underlying byte-stream transport connected to the remote client.
            renderer: Operation renderer for command syntax formatting.
            files: Plugin processor for resolving and loading client libraries and modules.
            timeout: Optional transport I/O timeout in seconds.
            buffer_size: Internal read chunk buffer size in bytes.
            fixed_nonce: Optional fixed transaction delimiter nonce.
            nonce_factory: Factory callable generating unique transaction nonces.
            initial_state: Initial lifecycle state of the connection.
            stage1_payload: Optional raw Stage-1 client bootstrap script transmitted during handshake for staged execution.
        """

        if buffer_size <= 0:
            raise config.ConnectionError("buffer_size must be > 0")

        self._transport = transport
        self._transport.timeout = timeout

        self._renderer = renderer
        self._files = files
        self._buffer_size = buffer_size
        self._fixed_nonce = fixed_nonce
        self._nonce_factory = nonce_factory
        self._current_nonce = fixed_nonce

        self._nonce_queue: deque[str] = deque()
        self._nonce_ready = util.TaskEvent()
        self._lock = util.TaskLock()

        self._state = initial_state
        self._stage1_payload = stage1_payload
        self._read_buffer = bytearray()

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
                "Framing": "ephemeral_envelope",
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

    @property
    def delim(self) -> bytes:
        """Delimiter sequence marking end of output for the active command nonce."""

        with self._lock:
            nonce = self._current_nonce

        if not nonce:
            raise config.ConnectionError("No active command nonce.")

        return f"__DECLUSOR_EOF_{nonce}__".encode("ascii")

    def handshake(self) -> None:
        """Perform the client initialization handshake."""

        self.ensure_can_handshake()

        self._state = contract.ConnectionState.INITIALIZING

        try:
            self._transport.establish()
        except config.ConnectionError as error:
            self.close()
            raise config.ConnectionHandshakeError("Failed establishing transport session.") from error

        if self._stage1_payload is not None:
            try:
                self._transport.write(self._stage1_payload + b"\x00")
            except (config.ConnectionClosed, config.ConnectionTimeoutError, config.ConnectionError) as error:
                self.close()
                raise config.ConnectionHandshakeError("Failed transmitting Stage 1 launcher payload.") from error

        libraries_payload = b"\n".join(self._files.load_all_libraries().values())

        try:
            self.write(libraries_payload)

            for _ in self.read():
                pass
        except (config.ConnectionClosed, config.ConnectionTimeoutError, config.ConnectionError) as error:
            self.close()
            raise config.ConnectionHandshakeError("Failed waiting for client handshake envelope.") from error

        self._state = contract.ConnectionState.CONNECTED

    def write(self, data: bytes, /, *, nonce: str | None = None) -> None:
        """Send data to the remote client enclosed in an ephemeral transaction envelope."""

        self.ensure_can_perform_io()

        active_nonce = nonce or self._fixed_nonce or self._nonce_factory()
        payload = active_nonce.encode("ascii") + b"\x00" + data + b"\x00"

        try:
            self._transport.write(payload)
        except (config.ConnectionClosed, config.ConnectionTimeoutError, config.ConnectionError) as error:
            raise config.ConnectionError(f"Failed to write to connection: {error}") from error

        with self._lock:
            self._nonce_queue.append(active_nonce)
            self._current_nonce = active_nonce
            self._nonce_ready.set()

    def read(self) -> Generator[bytes, None, None]:
        """Stream response chunks from the client until the ephemeral envelope delimiter."""

        self.ensure_can_perform_io()

        with self._lock:
            has_nonce = bool(self._nonce_queue)

        if not has_nonce:
            self._nonce_ready.wait(timeout=0.1)
            self.ensure_can_perform_io()

        with self._lock:
            if not self._nonce_queue:
                return

            nonce = self._nonce_queue.popleft()

            if not self._nonce_queue:
                self._nonce_ready.clear()

            self._current_nonce = nonce

        delim = self.delim
        delim_len = len(delim)

        buffer = self._read_buffer

        while True:
            pos = buffer.find(delim)

            if pos != -1:
                if pos > 0:
                    yield bytes(buffer[:pos])

                del buffer[: pos + delim_len]

                if buffer.startswith(b"\r\n"):
                    del buffer[:2]
                elif buffer.startswith(b"\n"):
                    del buffer[:1]

                with self._lock:
                    self._current_nonce = self._nonce_queue[0] if self._nonce_queue else None
                return

            keep_len = delim_len - 1

            if len(buffer) > keep_len:
                safe_cutoff = len(buffer) - keep_len

                yield bytes(buffer[:safe_cutoff])
                del buffer[:safe_cutoff]

            try:
                chunk = self._transport.read(self._buffer_size)
            except (config.ConnectionClosed, config.ConnectionTimeoutError):
                raise
            except config.ConnectionError as error:
                raise config.ConnectionClosed(f"Connection interrupted during read: {error}") from error

            if not chunk:
                raise config.ConnectionClosed("Connection closed by client during response stream.")

            buffer.extend(chunk)

    def __enter__(self) -> "ShellSocketConnection":
        """Enter context manager, returning self."""

        return self

    def __exit__(
        self,
        exc_type: object,
        exc_val: object,
        exc_tb: object,
    ) -> None:
        """Exit context manager, closing connection transport."""

        self.close()

    def close(self) -> None:
        """Close the underlying transport idempotently."""

        if self.is_closed:
            return

        self._state = contract.ConnectionState.CLOSED
        with self._lock:
            self._nonce_ready.set()
        self._transport.close()
