"""Concrete TCP socket transport implementing ITransport over standard sockets."""

import contextlib
import socket
from collections.abc import Iterator

from declusor import config, contract, util


class SocketTransport(contract.ITransport):
    """Production stream transport wrapping a connected Python socket.

    Translates low-level operating system socket exceptions (e.g. BrokenPipeError,
    ConnectionResetError, TimeoutError, OSError) into domain-level exceptions
    defined in declusor.config.
    """

    def __init__(self, sock: contract.ISocket, /, timeout: float | None = None) -> None:
        """Initialize the transport with an active socket."""

        if sock is None:
            raise TypeError("SocketTransport: 'sock' cannot be None.")

        self._socket = sock
        self._closed = False

        if timeout is not None:
            self.timeout = timeout

    @property
    def is_closed(self) -> bool:
        """Return True if the transport channel is closed, False otherwise."""

        return self._closed

    @property
    def timeout(self) -> float | None:
        """Transport I/O timeout in seconds, or None for indefinite blocking."""

        if self._closed:
            return None

        try:
            return self._socket.gettimeout()
        except OSError as err:
            raise config.ConnectionError(f"Failed to read socket timeout: {err}") from err

    @timeout.setter
    def timeout(self, value: float | None, /) -> None:
        """Set transport I/O timeout in seconds, or None for indefinite blocking."""

        if value is not None and value < 0:
            raise ValueError(f"Timeout must be non-negative, got {value}.")

        if self._closed:
            raise config.ConnectionClosed("Cannot set timeout on closed transport.")

        try:
            self._socket.settimeout(value)
        except OSError as err:
            raise config.ConnectionError(f"Failed to set socket timeout: {err}") from err

    @property
    def peer_address(self) -> str:
        """Representation of the remote endpoint (e.g. '192.168.1.10:4444')."""

        try:
            return util.format_endpoint(self._socket.getpeername())
        except OSError:
            return "unknown"

    @property
    def local_address(self) -> str:
        """Representation of the local endpoint (e.g. '127.0.0.1:4444')."""

        try:
            return util.format_endpoint(self._socket.getsockname())
        except OSError:
            return "unknown"

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read up to max_bytes from the socket."""

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        if self._closed:
            raise config.ConnectionClosed("Cannot read from closed transport.")

        with self._map_socket_errors("read"):
            data = self._socket.recv(max_bytes)

        return data if data else b""

    def write(self, data: bytes, /) -> None:
        """Transmit all bytes to the socket."""

        if self._closed:
            raise config.ConnectionClosed("Cannot write to closed transport.")

        if not data:
            return

        with self._map_socket_errors("write"):
            self._socket.sendall(data)

    def close(self) -> None:
        """Close the socket and release OS resources idempotently."""

        if self._closed:
            return

        self._closed = True

        with contextlib.suppress(OSError):
            self._socket.shutdown(socket.SHUT_RDWR)

        with contextlib.suppress(OSError):
            self._socket.close()

    @contextlib.contextmanager
    def _map_socket_errors(self, operation: str, /) -> Iterator[None]:
        """Translate OS socket errors into enriched domain connection exceptions."""

        try:
            yield
        except TimeoutError as err:
            active_timeout = self.timeout if not self._closed else None

            raise config.ConnectionTimeoutError(
                f"Socket {operation} timed out: {err}",
                timeout=active_timeout,
                operation=operation,
            ) from err
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError) as err:
            peer = self.peer_address
            self.close()

            raise config.ConnectionClosed(f"Socket connection closed: {err}", peer_address=peer) from err
        except OSError as err:
            raise config.ConnectionError(f"Socket {operation} error: {err}") from err
