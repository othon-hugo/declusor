"""Connection state machines, protocol profiles, and reverse-shell connection contracts."""

from abc import ABC, abstractmethod
from collections.abc import Generator, Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Self

from declusor import config

if TYPE_CHECKING:
    from .renderer import IOperationRenderer


class ConnectionState(StrEnum):
    """Lifecycle state machine for a client connection.

    States transition deterministically:
    ``CREATED`` -> ``INITIALIZING`` -> ``CONNECTED`` -> ``CLOSED``.
    """

    CREATED = "CREATED"
    """Connection instantiated but protocol handshake not yet initiated."""

    INITIALIZING = "INITIALIZING"
    """Protocol handshake is in progress."""

    CONNECTED = "CONNECTED"
    """Handshake completed successfully; channel is ready for command operations."""

    CLOSED = "CLOSED"
    """Connection terminated gracefully or due to underlying network failure."""

    @property
    def is_created(self) -> bool:
        """Indicate whether the connection state is CREATED."""

        return self == ConnectionState.CREATED

    @property
    def is_initializing(self) -> bool:
        """Indicate whether the connection state is INITIALIZING."""

        return self == ConnectionState.INITIALIZING

    @property
    def is_connected(self) -> bool:
        """Indicate whether the connection state is CONNECTED."""

        return self == ConnectionState.CONNECTED

    @property
    def is_closed(self) -> bool:
        """Indicate whether the connection state is CLOSED."""

        return self == ConnectionState.CLOSED

    @property
    def can_handshake(self) -> bool:
        """Indicate whether protocol handshake can be initiated in this state."""

        return self == ConnectionState.CREATED

    @property
    def can_perform_io(self) -> bool:
        """Indicate whether read or write operations can be performed in this state."""

        return self in (ConnectionState.CONNECTED, ConnectionState.INITIALIZING)

    def ensure_can_handshake(self) -> None:
        """Assert that this state permits protocol handshake.

        Raises:
            ConnectionError: If connection is closed or already initialized.
        """

        if self.is_closed:
            raise config.ConnectionError("Cannot initialize a closed connection.")

        if not self.can_handshake:
            raise config.ConnectionError("Connection is already initialized.")

    def ensure_can_perform_io(self) -> None:
        """Assert that this state permits write or read operations.

        Raises:
            ConnectionClosed: If connection is closed.
            ConnectionError: If connection is in CREATED state prior to handshake.
        """

        if self.is_closed:
            raise config.ConnectionClosed("Connection is closed.")

        if not self.can_perform_io:
            raise config.ConnectionError("Cannot perform I/O on connection that is not connected.")


class IConnection(ABC):
    """Manages an active network session with a remote client.

    Handles the full lifecycle of a connection: initialization (handshake),
    protocol-framed read/write over the transport layer, and graceful shutdown.
    Supports the context manager protocol — ``close()`` is called automatically
    on exit.
    """

    @abstractmethod
    def handshake(self) -> None:
        """Execute the plugin-specific handshake to initialize the session.

        Raises:
            ConnectionError: If the connection state does not permit a handshake.
            ConnectionHandshakeError: If protocol initialization fails.
        """

        raise NotImplementedError

    @property
    @abstractmethod
    def state(self) -> ConnectionState:
        """Current lifecycle state of the connection."""

        raise NotImplementedError

    @property
    def is_created(self) -> bool:
        """Indicate whether the connection is in the CREATED state."""

        return self.state.is_created

    @property
    def is_initializing(self) -> bool:
        """Indicate whether protocol handshake is currently in progress."""

        return self.state.is_initializing

    @property
    def is_connected(self) -> bool:
        """Indicate whether the connection is in the active CONNECTED state."""

        return self.state.is_connected

    @property
    def is_closed(self) -> bool:
        """Indicate whether the connection has been closed."""

        return self.state.is_closed

    @property
    def can_handshake(self) -> bool:
        """Indicate whether protocol handshake can be performed on the connection."""

        return self.state.can_handshake

    @property
    def can_perform_io(self) -> bool:
        """Indicate whether write and read operations can be performed on the connection."""

        return self.state.can_perform_io

    def ensure_can_handshake(self) -> None:
        """Assert that connection state permits protocol handshake.

        Raises:
            ConnectionError: If connection is closed or already initialized.
        """

        self.state.ensure_can_handshake()

    def ensure_can_perform_io(self) -> None:
        """Assert that connection state permits write or read operations.

        Raises:
            ConnectionClosed: If connection is closed.
            ConnectionError: If connection is in CREATED state prior to handshake.
        """

        self.state.ensure_can_perform_io()

    @property
    @abstractmethod
    def renderer(self) -> "IOperationRenderer":
        """The command syntax renderer for this connection."""

        raise NotImplementedError

    @property
    @abstractmethod
    def peer_address(self) -> str:
        """Representation of the remote peer endpoint (e.g. '192.168.1.10:54321')."""

        raise NotImplementedError

    @property
    @abstractmethod
    def local_address(self) -> str:
        """Representation of the local bound endpoint (e.g. '127.0.0.1:4444')."""

        raise NotImplementedError

    @property
    def metadata(self) -> Mapping[str, str]:
        """Optional protocol- or runtime-specific read-only connection metadata."""

        return MappingProxyType({})

    @property
    @abstractmethod
    def timeout(self) -> float | None:
        """Socket operation timeout, in seconds.

        Returns:
            Seconds to wait before a socket call times out, or ``None`` for
            no timeout (blocking indefinitely).
        """

        raise NotImplementedError

    @timeout.setter
    @abstractmethod
    def timeout(self, value: float | None, /) -> None:
        """Set the socket operation timeout.

        Args:
            value: Timeout in seconds, or ``None`` to block indefinitely.
        """

        raise NotImplementedError

    @abstractmethod
    def read(self) -> Generator[bytes, None, None]:
        """Stream response payload chunks from the remote client.

        The plugin's protocol determines how responses are framed and when the
        stream is complete. Protocol control frames are not yielded as payload.

        Yields:
            Successive byte chunks from the response payload.

        Raises:
            ConnectionClosed: If the remote peer closes during the response.
            ConnectionTimeoutError: If a transport operation times out.
            ConnectionError: If another transport or protocol I/O error occurs.
        """

        raise NotImplementedError

    @abstractmethod
    def write(self, content: bytes, /) -> None:
        """Send a payload to the remote client using the plugin's protocol framing.

        Args:
            content: The raw bytes payload to transmit.

        Raises:
            ConnectionClosed: If the remote peer is closed.
            ConnectionTimeoutError: If a transport operation times out.
            ConnectionError: If another transport or protocol I/O error occurs.
        """

        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        """Close the underlying transport and release all associated resources."""

        raise NotImplementedError

    def __enter__(self) -> Self:
        """Enter context manager, returning active connection instance."""

        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object) -> None:
        """Exit context manager, closing transport resources."""

        self.close()
