"""TCP network listener implementing ITransportListener with graceful connection acceptance."""

import contextlib
import errno
import ipaddress
import os
import socket
import sys
import threading
from collections.abc import Sequence
from typing import Final

from declusor import config, contract, util

from .socket_transport import SocketTransport

if sys.platform == "win32":
    _SO_EXCLUSIVEADDRUSE: Final[int | None] = socket.SO_EXCLUSIVEADDRUSE
else:
    _SO_EXCLUSIVEADDRUSE = None


class TcpListener(contract.ITransportListener):
    """TCP server listener that binds an address and accepts SocketTransport clients."""

    def __init__(self, host: str, port: int, backlog: int = config.DEFAULT_TCP_BACKLOG, /) -> None:
        """Bind and listen on the given host and port.

        Args:
            host: Interface IP or hostname to bind.
            port: Port number to bind (0 for OS-assigned ephemeral port).
            backlog: Connection backlog queue size. Defaults to ``config.DEFAULT_TCP_BACKLOG``.

        Raises:
            TypeError: If ``host`` is not a string or ``port`` is not an integer.
            ValueError: If host is invalid, port is outside ``0..65535``, or backlog is not positive.
            config.ConnectionError: If binding or listening fails.
        """

        validated_host = util.validate_host(host, label="Host")
        validated_port = util.validate_port(port, label="Port")

        if isinstance(backlog, bool) or not isinstance(backlog, int):
            raise TypeError(f"Backlog must be an integer, got {type(backlog).__name__}.")

        if backlog <= 0:
            raise ValueError(f"Backlog must be positive, got {backlog}.")

        self._host = validated_host
        self._closed = False
        self._state_lock = threading.Lock()
        self._accept_lock = threading.Lock()

        try:
            addresses = socket.getaddrinfo(str(validated_host), int(validated_port), type=socket.SOCK_STREAM, flags=socket.AI_PASSIVE)
        except OSError as err:
            self._closed = True
            hint = " (hostname could not be resolved; check the host or IP address)" if isinstance(err, socket.gaierror) else ""
            raise config.ConnectionError(f"Failed to bind TCP listener on {validated_host}:{validated_port}: {err}{hint}") from err

        if ":" not in validated_host:
            addresses = sorted(addresses, key=lambda entry: 0 if entry[0] == socket.AF_INET else 1)

        listener, bound_port = _bind_first_address(addresses, host=validated_host, port=validated_port, backlog=backlog)

        if listener is None:
            self._closed = True
            raise config.ConnectionError(f"Failed to bind TCP listener on {validated_host}:{validated_port}: no usable address")

        self._socket = listener
        self._bound_port = bound_port

    @property
    def is_closed(self) -> bool:
        """Return True if the listener is closed."""

        with self._state_lock:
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

        return util.format_endpoint((self._host, self._bound_port))

    @property
    def local_port(self) -> int:
        """Return the resolved local bound port number."""

        return self._bound_port

    def accept(self, timeout: float | None = None) -> SocketTransport:
        """Wait for and return an accepted incoming SocketTransport.

        Args:
            timeout: Optional seconds to wait before timing out.

        Returns:
            An active SocketTransport wrapping the accepted client socket.

        Raises:
            TypeError: If ``timeout`` is a ``bool`` or non-numeric.
            ValueError: If ``timeout`` is negative, NaN, or infinite.
            config.ConnectionTimeoutError: If timeout expires without an incoming connection.
            config.ConnectionClosed: If called on a closed listener.
            config.ConnectionError: If accept fails due to OS network error.
        """

        validated_timeout = util.validate_timeout(timeout, allow_zero=True, label="Timeout") if timeout is not None else None

        if self.is_closed:
            raise config.ConnectionClosed("Cannot accept on closed listener.")

        with self._accept_lock:
            if self.is_closed:
                raise config.ConnectionClosed("Cannot accept on closed listener.")

            try:
                self._socket.settimeout(validated_timeout)
                client_sock, _ = self._socket.accept()
            except (TimeoutError, BlockingIOError) as err:
                raise config.ConnectionTimeoutError(
                    f"Timed out after {validated_timeout}s waiting for incoming connection.",
                    timeout=validated_timeout,
                    operation="accept",
                ) from err
            except OSError as err:
                if self.is_closed:
                    raise config.ConnectionClosed("Listener was closed.") from err
                raise config.ConnectionError(f"Failed to accept connection: {err}") from err

        if self.is_closed:
            with contextlib.suppress(OSError):
                client_sock.close()
            raise config.ConnectionClosed("Listener was closed.")

        try:
            return SocketTransport(client_sock)
        except BaseException:
            with contextlib.suppress(OSError):
                client_sock.close()
            raise

    def close(self) -> None:
        """Stop listening and release the bound port idempotently."""

        with self._state_lock:
            if self._closed:
                return

            self._closed = True

        with contextlib.suppress(OSError):
            self._socket.shutdown(socket.SHUT_RDWR)

        with contextlib.suppress(OSError):
            self._socket.close()


def _bind_first_address(
    addresses: Sequence[tuple[socket.AddressFamily, socket.SocketKind, int, str, object]],
    *,
    host: str,
    port: int,
    backlog: int,
) -> tuple[socket.socket | None, int]:
    """Attempt to bind and listen on the first usable resolved address."""

    last_error: OSError | None = None

    for family, socket_type, protocol, _, address in addresses:
        candidate: socket.socket | None = None

        try:
            candidate = socket.socket(family, socket_type, protocol)
            _configure_bind_options(candidate, family=family, host=host)
            candidate.bind(address)  # type: ignore[arg-type]
            candidate.listen(backlog)
            return candidate, int(candidate.getsockname()[1])
        except OSError as err:
            last_error = err

            if candidate is not None:
                with contextlib.suppress(OSError):
                    candidate.close()
        except BaseException:
            if candidate is not None:
                with contextlib.suppress(OSError):
                    candidate.close()
            raise

    if last_error is not None:
        hint = _format_bind_hint(last_error)
        raise config.ConnectionError(f"Failed to bind TCP listener on {host}:{port}: {last_error}{hint}") from last_error

    return None, 0


def _configure_bind_options(
    candidate: socket.socket,
    *,
    family: int,
    host: str,
    is_windows: bool = os.name == "nt",
    exclusive_addr_opt: int | None = _SO_EXCLUSIVEADDRUSE,
) -> None:
    """Apply platform-safe address reuse and optional IPv6 dual-stack socket options."""

    if is_windows and exclusive_addr_opt is not None:
        candidate.setsockopt(socket.SOL_SOCKET, exclusive_addr_opt, 1)
    else:
        candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    if family == socket.AF_INET6 and _is_ipv6_unspecified(host):
        with contextlib.suppress(OSError):
            candidate.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)


def _is_ipv6_unspecified(host: str, /) -> bool:
    """Return True when ``host`` is the unspecified IPv6 wildcard address (``::``)."""

    if ":" not in host:
        return False

    try:
        return ipaddress.ip_address(host).is_unspecified
    except ValueError:
        return False


def _format_bind_hint(err: OSError, /) -> str:
    """Return an actionable operator hint for common TCP bind errors."""

    if err.errno == errno.EADDRINUSE:
        return " (port already in use; try another port)"

    if err.errno in (errno.EACCES, errno.EPERM):
        return " (permission denied; try a port >= 1024 or elevated privileges)"

    if err.errno == errno.EADDRNOTAVAIL:
        return " (address not available on any local interface; check the IP or bind 0.0.0.0)"

    return ""
