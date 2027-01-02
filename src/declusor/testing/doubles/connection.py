"""Deterministic connection test double managing state transitions."""

from collections.abc import Generator, Mapping, Sequence
from types import MappingProxyType
from typing import Self

from declusor import contract, util

from .profile import DummyOperationRenderer


class DummyConnection(contract.IConnection):
    """Fully-typed test double for active client network connections."""

    def __init__(
        self,
        client: contract.IOperationRenderer | None = None,
        incoming_chunks: Sequence[bytes] | None = None,
        initial_state: contract.ConnectionState = contract.ConnectionState.CREATED,
        transport: contract.ITransport | None = None,
        *,
        timeout: float | None = None,
        peer_address: str | None = None,
        local_address: str | None = None,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        """Initialize connection double with client renderer, incoming chunks, and state."""

        self._client: contract.IOperationRenderer = client or DummyOperationRenderer()
        self._state: contract.ConnectionState = initial_state
        self._timeout: float | None = None
        self._transport: contract.ITransport | None = transport
        if timeout is not None:
            self.timeout = timeout
        self._peer_address: str = (
            peer_address if peer_address is not None else (transport.peer_address if transport is not None else "127.0.0.1:54321")
        )
        self._local_address: str = (
            local_address if local_address is not None else (transport.local_address if transport is not None else "127.0.0.1:4444")
        )
        self._metadata: dict[str, str] = dict(metadata) if metadata is not None else {}
        self.written: list[bytes] = []
        self.incoming_chunks: list[bytes] = list(incoming_chunks) if incoming_chunks is not None else [b"chunk1\n", b"chunk2\n"]
        self.initialize_called: bool = False
        self.initialize_error: BaseException | None = None
        self.write_error: BaseException | None = None
        self.read_error: BaseException | None = None

    @property
    def state(self) -> contract.ConnectionState:
        """Return the current connection state."""

        return self._state

    @state.setter
    def state(self, value: contract.ConnectionState) -> None:
        """Update connection state."""

        self._state = value

    @property
    def renderer(self) -> contract.IOperationRenderer:
        """Return the active operation renderer."""

        return self._client

    @property
    def peer_address(self) -> str:
        """Return configured or transport-delegated remote peer address."""

        if self._transport is not None:
            return self._transport.peer_address

        return self._peer_address

    @property
    def local_address(self) -> str:
        """Return configured or transport-delegated local endpoint address."""

        if self._transport is not None:
            return self._transport.local_address

        return self._local_address

    @property
    def metadata(self) -> Mapping[str, str]:
        """Return read-only connection metadata dictionary."""

        return MappingProxyType(self._metadata)

    @property
    def timeout(self) -> float | None:
        """Return the connection timeout in seconds."""

        if self._transport is not None:
            return self._transport.timeout

        return self._timeout

    @timeout.setter
    def timeout(self, value: float | None, /) -> None:
        """Set connection timeout in seconds."""

        validated = util.validate_timeout(value, allow_zero=True, label="Timeout") if value is not None else None

        if self._transport is not None:
            self._transport.timeout = validated
            return

        self._timeout = validated

    def handshake(self) -> None:
        """Simulate protocol handshake."""

        self.ensure_can_handshake()
        self.initialize_called = True

        if self.initialize_error is not None:
            raise self.initialize_error

        self._state = contract.ConnectionState.CONNECTED

    def read(self) -> Generator[bytes, None, None]:
        """Yield simulated incoming bytes chunks."""

        self.ensure_can_perform_io()

        if self.read_error is not None:
            raise self.read_error

        yield from self.incoming_chunks

    def write(self, content: bytes, /) -> None:
        """Record transmitted bytes."""

        self.ensure_can_perform_io()

        if self.write_error is not None:
            raise self.write_error

        self.written.append(content)
        if self._transport is not None:
            self._transport.write(content)

    def close(self) -> None:
        """Simulate closing transport resources."""

        if self.is_closed:
            return

        self._state = contract.ConnectionState.CLOSED
        if self._transport is not None:
            self._transport.close()

    def __enter__(self) -> Self:
        """Enter context manager, returning self."""

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Exit context manager, closing simulated connection."""

        self.close()
