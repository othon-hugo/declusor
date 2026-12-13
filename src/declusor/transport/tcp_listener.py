"""TCP network listener implementing ITransportListener with graceful connection acceptance."""

import contextlib
import socket

from declusor import config, contract

from .socket_transport import SocketTransport


class TcpListener(contract.ITransportListener):
    """TCP server listener that binds an address and accepts SocketTransport clients."""

    def __init__(self, host: str, port: int, backlog: int = config.DEFAULT_TCP_BACKLOG, /) -> None:
        """Bind and listen on the given host and port.

        Args:
            host: Interface IP or hostname to bind.
            port: Port number to bind (0 for OS-assigned ephemeral port).
            backlog: Connection backlog queue size. Defaults to config.DEFAULT_TCP_BACKLOG.

        Raises:
            ValueError: If port is outside 0-65535 or backlog is not positive.
            ConnectionError: If binding or listening fails.
        """

        if not isinstance(host, str) or not host.strip():
            raise ValueError("Host cannot be empty.")

        if not config.MIN_PORT <= port <= config.MAX_PORT:
            raise ValueError(f"Port must be between {config.MIN_PORT} and {config.MAX_PORT}, got {port}.")

        if backlog <= 0:
            raise ValueError(f"Backlog must be positive, got {backlog}.")

        self._host = str(host)
        self._closed = False

        try:
            addresses = socket.getaddrinfo(str(host), int(port), type=socket.SOCK_STREAM, flags=socket.AI_PASSIVE)
        except OSError as err:
            self._closed = True
            raise config.ConnectionError(f"Failed to bind TCP listener on {host}:{port}: {err}") from err

        listener: socket.socket | None = None
        last_error: OSError | None = None

        for family, socket_type, protocol, _, address in addresses:
            candidate: socket.socket | None = None

            try:
                candidate = socket.socket(family, socket_type, protocol)
                candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                candidate.bind(address)
                candidate.listen(backlog)

                listener = candidate

                break
            except OSError as err:
                last_error = err

                if candidate is not None:
                    with contextlib.suppress(OSError):
                        candidate.close()

        if listener is None:
            self._closed = True

            detail = last_error or OSError("no usable address")
            raise config.ConnectionError(f"Failed to bind TCP listener on {host}:{port}: {detail}") from detail

        self._socket = listener
        self._bound_port = int(listener.getsockname()[1])

    @property
    def is_closed(self) -> bool:
        """Return True if the listener is closed."""

        return self._closed

    @property
    def host(self) -> str:
        """Return the bound host."""

        return self._host

    @property
    def port(self) -> int:
        """Return the bound port number."""

        return self._bound_port

    @property
    def local_endpoint(self) -> str:
        """Return the local listening endpoint description (e.g. '127.0.0.1:9000')."""

        host = f"[{self._host}]" if ":" in self._host and not self._host.startswith("[") else self._host
        return f"{host}:{self._bound_port}"

    def accept(self, timeout: float | None = None) -> SocketTransport:
        """Wait for and return an accepted incoming SocketTransport.

        Args:
            timeout: Optional seconds to wait before timing out.

        Returns:
            An active SocketTransport wrapping the accepted client socket.

        Raises:
            ConnectionTimeoutError: If timeout expires without an incoming connection.
            ConnectionClosed: If called on a closed listener.
            ConnectionError: If accept fails due to OS network error.
        """

        if self._closed:
            raise config.ConnectionClosed("Cannot accept on closed listener.")

        try:
            self._socket.settimeout(timeout)
            client_sock, _ = self._socket.accept()

            return SocketTransport(client_sock)
        except TimeoutError as err:
            raise config.ConnectionTimeoutError(
                f"Timed out after {timeout}s waiting for incoming connection.",
                timeout=timeout,
                operation="accept",
            ) from err
        except OSError as err:
            if self._closed:
                raise config.ConnectionClosed("Listener was closed.") from err
            raise config.ConnectionError(f"Failed to accept connection: {err}") from err

    def close(self) -> None:
        """Stop listening and release the bound port idempotently."""

        if self._closed:
            return

        self._closed = True

        with contextlib.suppress(OSError):
            self._socket.close()
