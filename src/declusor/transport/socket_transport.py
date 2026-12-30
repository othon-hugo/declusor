"""Concrete TCP socket transport implementing ITransport over standard sockets."""

import contextlib
import socket
import threading
from collections.abc import Iterator
from typing import Final

from declusor import config, contract, util

_UNKNOWN_ENDPOINT: Final[str] = "unknown"


class SocketTransport(contract.ITransport):
    """Production stream transport wrapping a connected Python socket.

    Translates low-level operating system socket exceptions (e.g. ``BrokenPipeError``,
    ``ConnectionResetError``, ``TimeoutError``, ``OSError``) into domain-level
    exceptions defined in ``declusor.config``.
    """

    def __init__(self, sock: contract.ISocket, /, timeout: float | None = None) -> None:
        """Initialize the transport with an active socket.

        Args:
            sock: Connected socket instance implementing ``contract.ISocket``.
            timeout: Optional initial timeout in seconds (``None`` for blocking).

        Raises:
            TypeError: If ``sock`` is ``None``.
            ValueError: If ``timeout`` is negative or non-finite.
        """

        if sock is None:
            raise TypeError("SocketTransport: 'sock' cannot be None.")

        self._socket = sock
        self._closed = False
        self._state_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._peer_address = self._resolve_endpoint(sock.getpeername)
        self._local_address = self._resolve_endpoint(sock.getsockname)
        self._timeout: float | None = None

        if timeout is not None:
            self.timeout = timeout
        else:
            with contextlib.suppress(OSError):
                self._timeout = sock.gettimeout()

    @property
    def is_closed(self) -> bool:
        """Return True if the transport channel is closed, False otherwise."""

        with self._state_lock:
            return self._closed

    @property
    def timeout(self) -> float | None:
        """Transport I/O timeout in seconds, or None for indefinite blocking."""

        with self._state_lock:
            if self._closed:
                return None

            try:
                current = self._socket.gettimeout()
            except OSError as err:
                raise config.ConnectionError(f"Failed to read socket timeout: {err}") from err

            self._timeout = current

            return current

    @timeout.setter
    def timeout(self, value: float | None, /) -> None:
        """Set transport I/O timeout in seconds, or None for indefinite blocking.

        Raises:
            TypeError: If ``value`` is a ``bool`` or non-numeric.
            ValueError: If ``value`` is negative, NaN, or infinite.
            config.ConnectionClosed: If called on a closed transport.
            config.ConnectionError: If the underlying socket rejects the timeout.
        """

        validated = util.validate_timeout(value, allow_zero=True, label="Timeout") if value is not None else None

        with self._state_lock:
            if self._closed:
                raise config.ConnectionClosed("Cannot set timeout on closed transport.")

            try:
                self._socket.settimeout(validated)
            except OSError as err:
                raise config.ConnectionError(f"Failed to set socket timeout: {err}") from err

            self._timeout = validated

    @property
    def peer_address(self) -> str:
        """Cached representation of the remote endpoint (e.g. '192.168.1.10:4444')."""

        return self._peer_address

    @property
    def local_address(self) -> str:
        """Cached representation of the local endpoint (e.g. '127.0.0.1:4444')."""

        return self._local_address

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read up to ``max_bytes`` from the socket.

        Args:
            max_bytes: Positive upper bound on bytes to read.

        Returns:
            Read bytes chunk, or ``b""`` on clean remote EOF.

        Raises:
            TypeError: If ``max_bytes`` is a ``bool`` or not an integer.
            ValueError: If ``max_bytes`` is not positive.
            config.ConnectionClosed: On closed transport or peer reset.
            config.ConnectionTimeoutError: If read times out.
            config.ConnectionError: On underlying OS socket error.
        """

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        if self.is_closed:
            raise config.ConnectionClosed("Cannot read from closed transport.")

        with self._read_lock:
            if self.is_closed:
                raise config.ConnectionClosed("Cannot read from closed transport.")

            with self._map_socket_errors("read"):
                data = self._socket.recv(max_bytes)

        return data

    def write(self, data: bytes, /) -> None:
        """Transmit all bytes to the socket.

        Args:
            data: Raw payload bytes to send.

        Raises:
            config.ConnectionClosed: On closed transport or peer reset.
            config.ConnectionTimeoutError: If write times out.
            config.ConnectionError: On underlying OS socket error.
        """

        if self.is_closed:
            raise config.ConnectionClosed("Cannot write to closed transport.")

        if not data:
            return

        with self._write_lock:
            if self.is_closed:
                raise config.ConnectionClosed("Cannot write to closed transport.")

            with self._map_socket_errors("write"):
                self._socket.sendall(data)

    def close(self) -> None:
        """Close the socket and release OS resources idempotently."""

        with self._state_lock:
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
        except (TimeoutError, BlockingIOError) as err:
            with self._state_lock:
                current_timeout = self._timeout if not self._closed else None

            raise config.ConnectionTimeoutError(
                f"Socket {operation} timed out: {err}",
                timeout=current_timeout,
                operation=operation,
            ) from err
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError) as err:
            peer = self._peer_address
            self.close()

            raise config.ConnectionClosed(f"Socket connection closed: {err}", peer_address=peer) from err
        except OSError as err:
            if self.is_closed:
                raise config.ConnectionClosed(f"Socket connection closed: {err}", peer_address=self._peer_address) from err

            raise config.ConnectionError(f"Socket {operation} error: {err}") from err

    @staticmethod
    def _resolve_endpoint(getter: object) -> str:
        """Format an endpoint tuple from a socket address accessor with safe fallback."""

        if not callable(getter):
            return _UNKNOWN_ENDPOINT

        try:
            return util.format_endpoint(getter(), fallback=_UNKNOWN_ENDPOINT)
        except OSError:
            return _UNKNOWN_ENDPOINT
