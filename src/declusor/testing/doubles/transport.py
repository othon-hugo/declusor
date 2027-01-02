"""Deterministic in-memory transport test doubles."""

import json
import queue
import threading
from collections import deque
from collections.abc import Callable, Mapping, Sequence

from declusor import config, contract, util


def _validate_read_max_bytes(max_bytes: int) -> None:
    """Validate that ``max_bytes`` is a positive integer (and not a bool)."""

    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
        raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

    if max_bytes <= 0:
        raise ValueError(f"max_bytes must be positive, got {max_bytes}.")


def _take_chunk(buffer: bytearray, max_bytes: int) -> bytes:
    """Slice and remove up to ``max_bytes`` from the front of ``buffer``."""

    chunk = bytes(buffer[:max_bytes])
    del buffer[:max_bytes]

    return chunk


class DummyTransport(contract.ITransport):
    """In-memory test double for ITransport.

    Records written bytes and replays pre-configured incoming chunks without
    network socket interaction. Allows simulating errors on establish, read, or write.
    """

    def __init__(
        self,
        incoming_data: bytes = b"",
        *,
        incoming_chunks: Sequence[bytes] = (),
        peer_address: str = "127.0.0.1:54321",
        local_address: str = "127.0.0.1:4444",
    ) -> None:
        """Initialize with optional pre-loaded incoming data and remote/local addresses."""

        self._peer_address = peer_address
        self._local_address = local_address
        self._closed = False
        self._timeout: float | None = None
        self._incoming: deque[bytes] = deque()

        if incoming_data:
            self._incoming.append(incoming_data)
        if incoming_chunks:
            self._incoming.extend(incoming_chunks)

        self._written = bytearray()
        self._write_history: list[bytes] = []
        self._simulated_establish_error: Exception | None = None
        self._simulated_read_error: Exception | None = None
        self._simulated_write_error: Exception | None = None
        self.establish_called: bool = False

    @property
    def is_closed(self) -> bool:
        """Return True if the transport is closed."""

        return self._closed

    @property
    def timeout(self) -> float | None:
        """Transport I/O timeout in seconds."""

        return self._timeout

    @timeout.setter
    def timeout(self, value: float | None, /) -> None:
        """Set transport I/O timeout in seconds."""

        self._timeout = util.validate_timeout(value, allow_zero=True, label="Timeout") if value is not None else None

    @property
    def peer_address(self) -> str:
        """Representation of the remote endpoint."""

        return self._peer_address

    @property
    def local_address(self) -> str:
        """Representation of the local endpoint."""

        return self._local_address

    @property
    def written_bytes(self) -> bytes:
        """Return all bytes accumulated from write calls."""

        return bytes(self._written)

    @property
    def write_history(self) -> list[bytes]:
        """Return individual chunks passed to each write call."""

        return list(self._write_history)

    def push_incoming(self, data: bytes, /) -> None:
        """Enqueue incoming data for subsequent read calls."""

        self._incoming.append(data)

    def simulate_error_on_establish(self, error: Exception, /) -> None:
        """Configure an exception to be raised on the next establish call."""

        self._simulated_establish_error = error

    def simulate_error_on_next_read(self, error: Exception, /) -> None:
        """Configure an exception to be raised on the next read call."""

        self._simulated_read_error = error

    def simulate_error_on_next_write(self, error: Exception, /) -> None:
        """Configure an exception to be raised on the next write call."""

        self._simulated_write_error = error

    def establish(self) -> None:
        """Record transport establishment or raise configured error."""

        if self._closed:
            raise config.ConnectionClosed("Cannot establish closed transport.")

        self.establish_called = True

        if self._simulated_establish_error is not None:
            err = self._simulated_establish_error
            self._simulated_establish_error = None
            raise err

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read queued incoming bytes."""

        _validate_read_max_bytes(max_bytes)

        if self._closed:
            raise config.ConnectionClosed("Cannot read from closed transport.")

        if self._simulated_read_error is not None:
            err = self._simulated_read_error
            self._simulated_read_error = None
            raise err

        if not self._incoming:
            return b""

        chunk = self._incoming.popleft()

        if len(chunk) <= max_bytes:
            return chunk

        self._incoming.appendleft(chunk[max_bytes:])

        return chunk[:max_bytes]

    def write(self, data: bytes, /) -> None:
        """Record written bytes."""

        if self._closed:
            raise config.ConnectionClosed("Cannot write to closed transport.")

        if self._simulated_write_error is not None:
            err = self._simulated_write_error
            self._simulated_write_error = None
            raise err

        self._written.extend(data)
        self._write_history.append(data)

    def close(self) -> None:
        """Close the transport idempotently."""

        self._closed = True


class MemoryTransport(contract.ITransport):
    """Full-duplex in-memory transport channel.

    Operates via thread-safe FIFO queues, allowing communication between two
    MemoryTransport endpoints without binding network sockets.
    """

    def __init__(
        self,
        inbox: queue.Queue[bytes | None],
        outbox: queue.Queue[bytes | None],
        peer_address: str,
        *,
        local_address: str = "memory://local",
        peer_closed_event: threading.Event | None = None,
        self_closed_event: threading.Event | None = None,
    ) -> None:
        """Initialize with inbox/outbox queues and remote/local endpoint descriptions."""

        self._inbox = inbox
        self._outbox = outbox
        self._peer_address = peer_address
        self._local_address = local_address
        self._closed = False
        self._timeout: float | None = None
        self._leftover = bytearray()
        self._peer_closed = False
        self._peer_closed_event = peer_closed_event
        self._self_closed_event = self_closed_event

    @property
    def is_closed(self) -> bool:
        """Return True if this transport endpoint is closed."""

        return self._closed

    @property
    def timeout(self) -> float | None:
        """Transport I/O timeout in seconds."""

        return self._timeout

    @timeout.setter
    def timeout(self, value: float | None, /) -> None:
        """Set transport I/O timeout in seconds."""

        self._timeout = util.validate_timeout(value, allow_zero=True, label="Timeout") if value is not None else None

    @property
    def peer_address(self) -> str:
        """Peer endpoint address."""

        return self._peer_address

    @property
    def local_address(self) -> str:
        """Local endpoint address."""

        return self._local_address

    def establish(self) -> None:
        """Verify neither this endpoint nor its peer is closed."""

        if self._closed:
            raise config.ConnectionClosed("Cannot establish closed transport.")

        if self._peer_closed_event is not None and self._peer_closed_event.is_set():
            raise config.ConnectionClosed("Cannot establish transport: peer has closed the connection.")

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read bytes from the inbox queue."""

        _validate_read_max_bytes(max_bytes)

        if self._closed:
            raise config.ConnectionClosed("Cannot read from closed transport.")

        if self._leftover:
            return _take_chunk(self._leftover, max_bytes)

        if self._peer_closed:
            return b""

        try:
            data = self._inbox.get(block=True, timeout=self._timeout)
        except queue.Empty as err:
            raise config.ConnectionTimeoutError(f"Timed out waiting for memory transport read after {self._timeout}s.") from err

        if self._closed:
            raise config.ConnectionClosed("Transport was closed while reading.")

        if data is None:
            self._peer_closed = True
            return b""

        if len(data) <= max_bytes:
            return data

        self._leftover.extend(data[max_bytes:])

        return data[:max_bytes]

    def write(self, data: bytes, /) -> None:
        """Write bytes to the outbox queue."""

        if self._closed:
            raise config.ConnectionClosed("Cannot write to closed transport.")

        if self._peer_closed_event is not None and self._peer_closed_event.is_set():
            raise config.ConnectionClosed("Cannot write to transport: peer has closed the connection.")

        if not data:
            return

        self._outbox.put(data)

    def close(self) -> None:
        """Close this endpoint, wake blocked readers, and signal EOF to the peer."""

        if self._closed:
            return

        self._closed = True
        if self._self_closed_event is not None:
            self._self_closed_event.set()
        self._outbox.put(None)
        self._inbox.put(None)


def create_memory_transport_pair(
    endpoint_a: str = "memory://client",
    endpoint_b: str = "memory://server",
) -> tuple[MemoryTransport, MemoryTransport]:
    """Create an interconnected pair of in-memory duplex transports."""

    q_a_to_b: queue.Queue[bytes | None] = queue.Queue()
    q_b_to_a: queue.Queue[bytes | None] = queue.Queue()
    a_closed = threading.Event()
    b_closed = threading.Event()

    trans_a = MemoryTransport(
        inbox=q_b_to_a,
        outbox=q_a_to_b,
        peer_address=endpoint_b,
        local_address=endpoint_a,
        peer_closed_event=b_closed,
        self_closed_event=a_closed,
    )
    trans_b = MemoryTransport(
        inbox=q_a_to_b,
        outbox=q_b_to_a,
        peer_address=endpoint_a,
        local_address=endpoint_b,
        peer_closed_event=a_closed,
        self_closed_event=b_closed,
    )

    return trans_a, trans_b


class MemoryTransportListener(contract.ITransportListener):
    """In-memory transport listener double for testing server lifecycles without sockets."""

    def __init__(
        self,
        endpoint: str = "memory://listener",
        *,
        local_port: int = 9000,
        incoming_transports: Sequence[contract.ITransport] | None = None,
    ) -> None:
        """Initialize listener with local endpoint description and optional queued transports."""

        self._endpoint = endpoint
        self._local_port = local_port
        self._closed = False
        self._queue: queue.Queue[contract.ITransport | None] = queue.Queue()
        self.accepted_count: int = 0

        if incoming_transports is not None:
            for item in incoming_transports:
                self.enqueue_transport(item)

    @property
    def local_endpoint(self) -> str:
        """Return the local listening endpoint description."""

        return self._endpoint

    @property
    def local_port(self) -> int:
        """Return the simulated bound port number."""

        return self._local_port

    @property
    def is_closed(self) -> bool:
        """Return True if the listener is closed."""

        return self._closed

    def enqueue_transport(self, transport: contract.ITransport, /) -> None:
        """Enqueue an accepted transport for accept() to return."""

        if self._closed:
            raise config.ConnectionClosed("Cannot enqueue transport on closed listener.")

        self._queue.put(transport)

    def create_client(self, client_endpoint: str = "memory://client") -> MemoryTransport:
        """Create a paired MemoryTransport, enqueue the server side, and return the client."""

        client, server = create_memory_transport_pair(
            endpoint_a=client_endpoint,
            endpoint_b=self._endpoint,
        )

        self.enqueue_transport(server)

        return client

    def accept(self, timeout: float | None = None) -> contract.ITransport:
        """Return an enqueued transport, waiting up to timeout seconds."""

        if self._closed:
            raise config.ConnectionClosed("Cannot accept on closed listener.")

        try:
            transport = self._queue.get(block=True, timeout=timeout)
        except queue.Empty as err:
            raise config.ConnectionTimeoutError(f"Timed out after {timeout}s waiting for incoming connection.") from err

        if transport is None or self._closed:
            raise config.ConnectionClosed("Listener was closed while waiting for connection.")

        self.accepted_count += 1

        return transport

    def close(self) -> None:
        """Close the listener idempotently and wake any blocked accept() caller."""

        if self._closed:
            return

        self._closed = True
        self._queue.put(None)


class DummyTransportLayer(contract.ITransportLayer):
    """Composable ``ITransportLayer`` double with optional read/write byte transforms."""

    def __init__(
        self,
        transport: contract.ITransport,
        /,
        *,
        read_transform: Callable[[bytes], bytes] | None = None,
        write_transform: Callable[[bytes], bytes] | None = None,
    ) -> None:
        """Initialize the transport layer double wrapping ``transport``."""

        super().__init__(transport)
        self._read_transform = read_transform
        self._write_transform = write_transform
        self.establish_calls: int = 0
        self.read_calls: list[int] = []
        self.write_calls: list[bytes] = []

    def establish(self) -> None:
        """Record establishment and delegate to the underlying transport."""

        self.establish_calls += 1
        super().establish()

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read from underlying transport and apply optional ``read_transform``."""

        self.read_calls.append(max_bytes)
        data = self._transport.read(max_bytes)

        if self._read_transform is not None and data:
            return self._read_transform(data)

        return data

    def write(self, data: bytes, /) -> None:
        """Apply optional ``write_transform`` and forward bytes to underlying transport."""

        self.write_calls.append(data)
        payload = self._write_transform(data) if self._write_transform is not None else data
        self._transport.write(payload)


class DummyTransportConfig(contract.ParsedArguments, total=False):
    """Configuration options for DummyTransportExtension."""


class DummyTransportRuntime(contract.ITransportRuntime):
    """Deterministic in-memory transport runtime double."""

    def __init__(
        self,
        *,
        listener_factory: Callable[[], contract.ITransportListener] | None = None,
        wrapper: Callable[[contract.ITransport], contract.ITransport] | None = None,
        connectors: Mapping[str, str] | None = None,
        transport_name: str = "dummy_transport",
        host: str = "127.0.0.1",
        port: int = 9000,
        timeout: float | None = None,
    ) -> None:
        """Initialize transport runtime double with optional custom listener, wrapper, and connectors."""

        self._transport_name = transport_name
        self._host = host
        self._port = port
        self._timeout = timeout
        self._listener_factory = listener_factory or MemoryTransportListener
        self._wrapper = wrapper
        self._custom_connectors: dict[str, str] | None = dict(connectors) if connectors is not None else None
        self.created_listeners: list[contract.ITransportListener] = []
        self.wrapped_transports: list[contract.ITransport] = []
        self.rendered_connectors: list[str] = []

    def create_listener(self) -> contract.ITransportListener:
        """Create and record a listener double."""

        listener = self._listener_factory()
        self.created_listeners.append(listener)
        return listener

    def wrap_transport(self, transport: contract.ITransport, /) -> contract.ITransport:
        """Wrap and record the accepted transport."""

        if transport is None:
            raise TypeError("DummyTransportRuntime.wrap_transport: 'transport' cannot be None.")

        wrapped = self._wrapper(transport) if self._wrapper is not None else transport

        if self._timeout is not None:
            wrapped.timeout = self._timeout

        self.wrapped_transports.append(wrapped)
        return wrapped

    def render_client_connector(
        self,
        target_runtime: str,
        /,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> str:
        """Return configured target-side connector snippet or raise TransportError."""

        self.rendered_connectors.append(target_runtime)

        if self._custom_connectors is not None:
            if target_runtime not in self._custom_connectors:
                raise config.TransportError(
                    f"Transport {self._transport_name!r} does not support target runtime {target_runtime!r}.",
                    transport_name=self._transport_name,
                )

            return self._custom_connectors[target_runtime]

        effective_host = host if host is not None else self._host
        effective_port = port if port is not None else self._port

        if target_runtime == config.TargetRuntime.PYTHON.value:
            return _build_default_python_connector(effective_host, effective_port, timeout=self._timeout)

        if target_runtime == config.TargetRuntime.BASH.value:
            return f'if ! {{ true >&3; }} 2>/dev/null; then exec 3<>"/dev/tcp/{effective_host}/{effective_port}" || exit 1; fi'

        raise config.TransportError(
            f"Transport {self._transport_name!r} does not support target runtime {target_runtime!r}.",
            transport_name=self._transport_name,
        )


class DummyTransportExtension(contract.ITransportExtension[DummyTransportConfig]):
    """Fully-typed transport extension implementing ITransportExtension for tests."""

    name: str = "dummy_transport"
    """Unique test transport identifier."""

    description: str = "Dummy wire transport for unit tests"
    """Human-readable description string."""

    version: str = "1.0.0"
    """SemVer version string."""

    author: str = "Test Suite"
    """Author name string."""

    options_type = DummyTransportConfig
    """Parsed options schema type."""

    supported_runtimes: frozenset[str] = frozenset(
        {
            config.TargetRuntime.PYTHON.value,
            config.TargetRuntime.BASH.value,
        }
    )
    """Supported target runtime identifiers."""

    configured_parsers: list[contract.IArgumentParser] = []
    """Record of parsers passed to configure_parser."""

    runtime_instance: contract.ITransportRuntime | None = None
    """Configured runtime instance returned by build_runtime."""

    validation_error: BaseException | None = None
    """Configured exception raised by validate."""

    def __init_subclass__(cls, **kwargs: object) -> None:
        """Isolate mutable class-level tracking state for every subclass."""

        super().__init_subclass__(**kwargs)
        cls.configured_parsers = []
        cls.runtime_instance = None
        cls.validation_error = None

    @classmethod
    def reset(cls) -> None:
        """Reset static test tracking state."""

        cls.configured_parsers.clear()
        cls.runtime_instance = None
        cls.validation_error = None

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Record parser configuration call."""

        cls.configured_parsers.append(parser)

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> DummyTransportConfig:
        """Return dummy transport options instance."""

        return DummyTransportConfig()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: DummyTransportConfig,
        /,
        *,
        timeout: float | None = None,
    ) -> contract.TransportConfig[DummyTransportConfig]:
        """Build transport configuration instance."""

        return contract.TransportConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            timeout=timeout,
        )

    @classmethod
    def validate(cls, transport_config: contract.TransportConfig[DummyTransportConfig], /) -> None:
        """Execute validation barrier, raising configured error if set."""

        if cls.validation_error is not None:
            raise cls.validation_error

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[DummyTransportConfig], /) -> contract.ITransportRuntime:
        """Build configured transport runtime instance double."""

        return cls.runtime_instance or DummyTransportRuntime(
            transport_name=cls.name,
            host=transport_config.effective_connect_host,
            port=transport_config.port,
            timeout=transport_config.timeout,
        )


def _build_default_python_connector(host: str, port: int, *, timeout: float | None = None) -> str:
    """Build a Python 3.6+ TCP connector double supporting both ``_connect()`` and ``_connect(sock)``."""

    host_literal = json.dumps(host)
    timeout_literal = "None" if timeout is None else repr(timeout)

    return (
        "import socket\n"
        "class _DummyClientChannel:\n"
        "    def __init__(self, s):\n"
        "        self._s = s\n"
        "    def read_exact(self, n):\n"
        "        b = bytearray()\n"
        "        while len(b) < n:\n"
        "            c = self._s.recv(min(n - len(b), 4096))\n"
        "            if not c:\n"
        "                return None\n"
        "            b.extend(c)\n"
        "        return bytes(b)\n"
        "    def write(self, d):\n"
        "        if d:\n"
        "            self._s.sendall(d)\n"
        "    def close(self):\n"
        "        try:\n"
        "            self._s.close()\n"
        "        except OSError:\n"
        "            pass\n"
        "def _connect(sock=None):\n"
        f"    s = sock if sock is not None else socket.create_connection(({host_literal}, {port}), timeout={timeout_literal})\n"
        "    return _DummyClientChannel(s)"
    )
