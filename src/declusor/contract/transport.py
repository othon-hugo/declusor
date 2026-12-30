"""Physical transport abstractions, stream decorators, and network listener interfaces."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol, Self, final

from declusor import config

from ._validation import validate_endpoint_fields
from .compatibility import TargetRuntimeId, TransportCapabilities
from .extension import IExtension

if TYPE_CHECKING:
    from .parser import IArgumentParser, ParsedArguments

type TransportExtensionType = type["ITransportExtension[ParsedArguments]"]
"""Concrete transport extension class type."""


class ISocket(Protocol):
    """Protocol for socket objects utilized by stream transports."""

    def recv(self, bufsize: int, /) -> bytes:
        """Receive data from the socket."""

        ...

    def sendall(self, data: bytes, /) -> None:
        """Send all data to the socket."""

        ...

    def settimeout(self, value: float | None, /) -> None:
        """Set a timeout on blocking socket operations."""

        ...

    def gettimeout(self) -> float | None:
        """Get the timeout of the socket."""

        ...

    def getpeername(self) -> object:
        """Return the remote address to which the socket is connected."""

        ...

    def getsockname(self) -> object:
        """Return the local address to which the socket is bound."""

        ...

    def shutdown(self, how: int, /) -> None:
        """Shut down one or both halves of the connection."""

        ...

    def close(self) -> None:
        """Close the socket."""

        ...


class ITransport(ABC):
    """Bidirectional byte-stream transport channel.

    Abstracts low-level stream communication (TCP sockets, TLS, Unix domain sockets,
    pipes, or in-memory byte streams) away from session-layer protocols.
    """

    @property
    @abstractmethod
    def is_closed(self) -> bool:
        """Return True if the transport channel is closed, False otherwise."""

        raise NotImplementedError

    @property
    @abstractmethod
    def timeout(self) -> float | None:
        """Transport I/O timeout in seconds, or None for indefinite blocking."""

        raise NotImplementedError

    @timeout.setter
    @abstractmethod
    def timeout(self, value: float | None, /) -> None:
        """Set transport I/O timeout in seconds, or None for indefinite blocking."""

        raise NotImplementedError

    @property
    @abstractmethod
    def peer_address(self) -> str:
        """Representation of the remote endpoint (e.g. '192.168.1.10:4444')."""

        raise NotImplementedError

    @property
    @abstractmethod
    def local_address(self) -> str:
        """Representation of the local endpoint (e.g. '0.0.0.0:4444')."""

        raise NotImplementedError

    @property
    def metadata(self) -> Mapping[str, str]:
        """Optional read-only transport metadata exposed to session diagnostics."""

        return MappingProxyType({})

    def establish(self) -> None:
        """Establish optional transport-layer session state before protocol I/O.

        Plain transports and stateless decorators do nothing. Secure or
        authenticated layers may override this method to perform their own
        negotiation before the plugin-specific connection handshake begins.

        Must be idempotent — repeated calls on an already-established transport
        must succeed without re-running wire handshakes.
        """

        return None

    @abstractmethod
    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read up to max_bytes from the transport.

        Returns:
            The read bytes chunk. Returns empty bytes (b"") on EOF or remote closure.

        Raises:
            ConnectionTimeoutError: If read times out.
            ConnectionClosed: If called on a closed transport.
            ConnectionError: On general I/O or transport failure.
        """

        raise NotImplementedError

    def read_exact(
        self,
        count: int,
        /,
        *,
        max_bytes: int | None = config.MAX_TLV_FRAME_SIZE,
    ) -> bytes:
        """Read exactly ``count`` bytes from the transport, blocking until complete.

        Accumulates chunks defensively via ``read()``.

        Args:
            count: Number of bytes to read. Must be non-negative and within ``max_bytes``.
            max_bytes: Optional upper bound guarding against unbounded memory allocation.

        Returns:
            Exactly ``count`` bytes.

        Raises:
            TypeError: If ``count`` is a ``bool`` or not an ``int``.
            ConnectionClosed: If EOF is reached before ``count`` bytes are read.
            ConnectionTimeoutError: If read times out.
            ConnectionError: On general I/O or transport failure.
            ValueError: If ``count < 0`` or ``count`` exceeds ``max_bytes``.
        """

        if isinstance(count, bool) or not isinstance(count, int):
            raise TypeError(f"Count must be an integer, got {type(count).__name__}.")

        if count < 0:
            raise ValueError(f"Count must be non-negative, got {count}.")

        if max_bytes is not None:
            if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
                raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

            if max_bytes < 0:
                raise ValueError(f"max_bytes must be non-negative, got {max_bytes}.")

        if max_bytes is not None and count > max_bytes:
            raise ValueError(f"Count ({count} bytes) exceeds maximum limit ({max_bytes} bytes).")

        if count == 0:
            return b""

        buffer = bytearray()

        while len(buffer) < count:
            remaining = count - len(buffer)

            try:
                chunk = self.read(min(remaining, config.DEFAULT_BUFFER_SIZE))
            except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
                if buffer:
                    self.close()
                raise

            if not chunk:
                self.close()
                raise config.ConnectionClosed(f"Transport closed prematurely: expected {count} bytes, received {len(buffer)}.")

            buffer.extend(chunk)

        return bytes(buffer)

    @abstractmethod
    def write(self, data: bytes, /) -> None:
        """Transmit all bytes to the transport.

        Guarantees that all bytes in `data` are written before returning.

        Args:
            data: Raw bytes to send.

        Raises:
            ConnectionClosed: If called on a closed transport or remote closed.
            ConnectionTimeoutError: If transmission exceeds timeout.
            ConnectionError: On transport I/O failure.
        """

        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        """Close the transport and release underlying resources.

        Must be idempotent — repeated calls must not raise an error.
        """

        raise NotImplementedError

    def __enter__(self) -> Self:
        """Enter context manager, returning self."""

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Exit context manager, closing the transport."""

        self.close()


class ITransportLayer(ITransport, ABC):
    """Abstract base for transport decorators that wrap an underlying transport.

    Provides delegation of lifecycle properties (``is_closed``, ``timeout``,
    ``peer_address``, ``local_address``), ``establish()``, and resource management
    (``close()``) to the underlying transport. Subclasses implement only ``read()``
    and ``write()`` to transform the byte stream.

    This enables composable transport stacking where each layer intercepts and
    transforms data while delegating connection lifecycle to the base transport::

        raw     = SocketTransport(sock)
        xored   = XorTransport(raw, key=b"secret")
        # xored.read()  → decrypts bytes from raw.read()
        # xored.write() → encrypts bytes via raw.write()
    """

    def __init__(self, transport: ITransport, /) -> None:
        """Initialize the transport layer with an underlying transport.

        Args:
            transport: The transport to wrap and delegate lifecycle operations to.

        Raises:
            TypeError: If ``transport`` is ``None``.
        """

        if transport is None:
            raise TypeError("ITransportLayer: 'transport' cannot be None.")

        self._transport = transport

    @property
    def underlying(self) -> ITransport:
        """The wrapped transport instance."""

        return self._transport

    @property
    def is_closed(self) -> bool:
        """Return True if the underlying transport is closed."""

        return self._transport.is_closed

    @property
    def timeout(self) -> float | None:
        """Transport I/O timeout delegated from underlying transport."""

        return self._transport.timeout

    @timeout.setter
    def timeout(self, value: float | None, /) -> None:
        """Set transport I/O timeout on the underlying transport."""

        self._transport.timeout = value

    @property
    def peer_address(self) -> str:
        """Remote endpoint address delegated from underlying transport."""

        return self._transport.peer_address

    @property
    def local_address(self) -> str:
        """Local endpoint address delegated from underlying transport."""

        return self._transport.local_address

    @property
    def metadata(self) -> Mapping[str, str]:
        """Read-only transport metadata delegated from underlying transport."""

        return self._transport.metadata

    def establish(self) -> None:
        """Establish the wrapped transport layer before protocol I/O."""

        self._transport.establish()

    def close(self) -> None:
        """Close the underlying transport."""

        self._transport.close()


class ITransportListener(ABC):
    """Listens for and accepts incoming transport connections."""

    @property
    @abstractmethod
    def local_endpoint(self) -> str:
        """Return the local listening endpoint description (e.g. '127.0.0.1:9000')."""

        raise NotImplementedError

    @property
    @abstractmethod
    def local_port(self) -> int:
        """Return the resolved local bound port (non-zero after ephemeral port 0 bind)."""

        raise NotImplementedError

    @abstractmethod
    def accept(self, timeout: float | None = None) -> ITransport:
        """Wait for and return an accepted incoming ITransport.

        Args:
            timeout: Optional seconds to wait before timing out.

        Returns:
            An active, connected ITransport instance.

        Raises:
            ConnectionTimeoutError: If timeout expires without an incoming connection.
            ConnectionClosed: If called on a closed listener.
            ConnectionError: If binding, listening, or accepting fails.
        """

        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        """Stop listening and release the bound port / address.

        Must be idempotent.
        """

        raise NotImplementedError

    def __enter__(self) -> Self:
        """Enter context manager, returning self."""

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Exit context manager, closing the listener."""

        self.close()


@dataclass(frozen=True)
class TransportConfig[T: ParsedArguments]:
    """Configuration produced by a transport extension.

    Stores the server listener endpoint and transport-specific options produced
    during command-line parsing.
    """

    kind: str
    """Registered identifier of the transport implementation."""

    host: str
    """Host address used by the transport listener."""

    port: int
    """Port used by the transport listener."""

    options: T
    """Transport-specific configuration options, typed to the transport's TypedDict."""

    options_type: type[T]
    """The concrete TypedDict class for this transport's parsed options."""

    timeout: float | None = None
    """Optional transport I/O timeout in seconds."""

    connect_host: str | None = None
    """Optional remote connect address embedded in client connectors when binding a wildcard host."""

    @property
    def effective_connect_host(self) -> str:
        """Return the remote address clients should dial (``connect_host`` or ``host``)."""

        return self.connect_host if self.connect_host is not None else self.host

    def __post_init__(self) -> None:
        """Enforce fail-fast invariants on transport configuration fields."""

        validate_endpoint_fields(
            owner="TransportConfig",
            kind=self.kind,
            host=self.host,
            port=self.port,
            timeout=self.timeout,
            connect_host=self.connect_host,
        )


class ITransportRuntime(ABC):
    """Runtime used by the service to operate a configured transport.

    Encapsulates both sides of the wire protocol: server-side listener/wrapper
    creation and target-side client connector generation for supported target
    runtimes.
    """

    @abstractmethod
    def create_listener(self) -> ITransportListener:
        """Create and bind a server-side transport listener for this configuration.

        Returns:
            An active ``ITransportListener`` ready to accept incoming connections.
        """

        raise NotImplementedError

    @abstractmethod
    def wrap_transport(self, transport: ITransport, /) -> ITransport:
        """Wrap an accepted physical transport with this transport's protocol layer.

        Args:
            transport: Accepted raw transport channel.

        Returns:
            The base transport itself (for plain transports) or a wrapped ``ITransportLayer``.
        """

        raise NotImplementedError

    @abstractmethod
    def render_client_connector(
        self,
        target_runtime: TargetRuntimeId,
        /,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> str:
        """Render the target-side client connector snippet for ``target_runtime``.

        Args:
            target_runtime: Target runtime identifier (e.g. 'python', 'bash').
            host: Optional override connect host (e.g. resolved ``--connect-host``).
            port: Optional override connect port (e.g. bound port after ephemeral port 0 bind).

        Returns:
            Self-contained connector code snippet compatible with ``target_runtime``.

        Raises:
            config.TransportError: If ``target_runtime`` is not supported by this transport.
        """

        raise NotImplementedError


class ITransportExtension[T: ParsedArguments](IExtension[T], ABC):
    """Extension point for registering dynamically discoverable wire transports.

    Each autonomous transport subclasses ``ParsedArguments`` to declare its own
    typed options (e.g. ``XorTransportConfig``), then subclasses
    ``ITransportExtension[XorTransportConfig]`` and provides concrete
    implementations for all abstract methods.
    """

    supported_runtimes: frozenset[str] = frozenset()
    """Set of target runtime identifiers supported by this transport's client connectors."""

    binary_safe: bool = True
    """Whether this transport preserves arbitrary binary bytes without corruption."""

    supports_socket_upgrade: bool = True
    """Whether this transport's client connector can upgrade an existing socket in STAGED mode."""

    @classmethod
    @final
    def capabilities(cls) -> TransportCapabilities:
        """Return the immutable capability descriptor for this transport extension."""

        return TransportCapabilities(
            supported_runtimes=cls.supported_runtimes,
            binary_safe=cls.binary_safe,
            supports_socket_upgrade=cls.supports_socket_upgrade,
        )

    @classmethod
    @abstractmethod
    def configure_parser(cls, parser: "IArgumentParser", /) -> None:
        """Register transport-specific command-line arguments.

        Args:
            parser: Argument parser that receives the transport-specific options.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> T:
        """Construct transport-specific typed options from the parsed namespace dict.

        Args:
            raw: Residual argument mapping after common keys have been removed.

        Returns:
            A fully typed instance of ``T``.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def validate(cls, transport_config: "TransportConfig[T]", /) -> None:
        """Validate a transport configuration.

        Args:
            transport_config: Configuration produced by ``build_config``.

        Raises:
            config.ParserError: If the configuration is invalid.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: T,
        /,
        *,
        timeout: float | None = None,
    ) -> "TransportConfig[T]":
        """Build a transport configuration from endpoint parameters and typed options.

        Args:
            host: Host address the transport listener will bind to.
            port: Port the transport listener will listen on.
            options: Transport-specific options produced by ``extract_options``.
            timeout: Optional transport I/O timeout in seconds.

        Returns:
            Immutable configuration object for the selected transport.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def build_runtime(cls, transport_config: "TransportConfig[T]", /) -> "ITransportRuntime":
        """Build the runtime for a validated transport configuration.

        Args:
            transport_config: Configuration produced by ``build_config``.

        Returns:
            Runtime providing listener creation, stream wrapping, and client connectors.
        """

        raise NotImplementedError
