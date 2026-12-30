"""Unit tests verifying ITransport contracts and default methods."""

import inspect

import pytest

from declusor import config, contract
from declusor.testing import DummyTransport, MemoryTransportListener

# [Test Cases]


class TestITransport:
    """Test suite for ITransport base contract and stream helpers."""

    def test_transport_direct_instantiation__raises_type_error(self) -> None:
        """Verify ITransport cannot be instantiated directly due to abstract methods."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.ITransport()  # type: ignore[abstract]

    def test_transport_read_exact_zero_count__returns_empty_bytes(self) -> None:
        """Verify read_exact with count=0 immediately returns empty bytes without reading."""

        transport = DummyTransport(incoming_data=b"unconsumed_stream_data")

        result = transport.read_exact(0)

        assert result == b""

    def test_transport_read_exact_negative_count__raises_value_error(self) -> None:
        """Verify read_exact with negative count raises ValueError."""

        transport = DummyTransport()

        with pytest.raises(ValueError, match="Count must be non-negative, got -1."):
            transport.read_exact(-1)

    def test_transport_read_exact_single_chunk__returns_exact_bytes(self) -> None:
        """Verify read_exact returns full payload when satisfied in a single read."""

        transport = DummyTransport(incoming_data=b"hello world")

        result = transport.read_exact(11)

        assert result == b"hello world"

    def test_transport_read_exact_fragmented_chunks__accumulates_into_exact_bytes(self) -> None:
        """Verify read_exact accumulates across multiple fragmented stream chunks."""

        transport = DummyTransport(incoming_chunks=[b"chunk_", b"by_", b"chunk"])

        result = transport.read_exact(14)

        assert result == b"chunk_by_chunk"

    def test_transport_read_exact_excess_stream_data__preserves_unread_bytes(self) -> None:
        """Verify read_exact reads only the requested count and leaves remaining stream data."""

        transport = DummyTransport(incoming_data=b"ABCDEFGHIJ")

        first_chunk = transport.read_exact(4)
        remaining_chunk = transport.read(6)

        assert first_chunk == b"ABCD"
        assert remaining_chunk == b"EFGHIJ"

    def test_transport_read_exact_premature_eof__raises_connection_closed(self) -> None:
        """Verify read_exact closes fail-closed and raises ConnectionClosed on premature EOF."""

        transport = DummyTransport(incoming_data=b"short")

        with pytest.raises(config.ConnectionClosed, match="Transport closed prematurely: expected 10 bytes, received 5."):
            transport.read_exact(10)

        assert transport.is_closed is True

    def test_transport_read_exact__timeout_at_zero_bytes__leaves_transport_open(self) -> None:
        """Verify timeout before any byte is consumed leaves the transport open."""

        transport = DummyTransport()
        transport.simulate_error_on_next_read(config.ConnectionTimeoutError("boundary timeout"))

        with pytest.raises(config.ConnectionTimeoutError, match="boundary timeout"):
            transport.read_exact(8)

        assert transport.is_closed is False

    def test_transport_read_exact__timeout_after_partial_bytes__closes_transport_fail_closed(self) -> None:
        """Verify timeout after partial bytes closes the transport to prevent stream desync."""

        class _PartialFailTransport(DummyTransport):
            def __init__(self, error: Exception) -> None:
                super().__init__(incoming_chunks=[b"ABCD"])
                self._error = error
                self._calls = 0

            def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
                self._calls += 1
                if self._calls == 2:
                    raise self._error
                return super().read(max_bytes)

        timeout_transport = _PartialFailTransport(config.ConnectionTimeoutError("mid-read timeout"))
        with pytest.raises(config.ConnectionTimeoutError, match="mid-read timeout"):
            timeout_transport.read_exact(8)
        assert timeout_transport.is_closed is True

        error_transport = _PartialFailTransport(config.ConnectionError("mid-read error"))
        with pytest.raises(config.ConnectionError, match="mid-read error"):
            error_transport.read_exact(8)
        assert error_transport.is_closed is True

    def test_transport_context_manager_scope__returns_self_and_closes_on_exit(self) -> None:
        """Verify context manager protocol returns self and closes transport upon exit."""

        transport = DummyTransport()

        with transport as active_transport:
            assert active_transport is transport
            assert active_transport.is_closed is False

        assert transport.is_closed is True

    def test_transport_context_manager_scope__exception_raised__closes_on_exit(self) -> None:
        """Verify context manager protocol guarantees invoking close even when exception is raised."""

        transport = DummyTransport()

        with pytest.raises(RuntimeError, match="stream failure"):
            with transport:
                raise RuntimeError("stream failure")

        assert transport.is_closed is True

    def test_transport_read_exact__keyword_argument__raises_type_error(self) -> None:
        """Verify read_exact enforces positional-only argument passing."""

        transport = DummyTransport()

        with pytest.raises(TypeError, match="positional-only"):
            transport.read_exact(count=5)  # type: ignore[call-arg]

    def test_transport_metadata__defaults_to_empty_mapping(self) -> None:
        """Verify ITransport.metadata returns an empty read-only mapping by default."""

        transport = DummyTransport()

        assert dict(transport.metadata) == {}

    def test_transport_read_exact__invalid_max_bytes__raises_type_or_value_error(self) -> None:
        """Reject boolean max_bytes with TypeError and negative max_bytes with ValueError."""

        transport = DummyTransport()

        with pytest.raises(TypeError, match="integer"):
            transport.read_exact(1, max_bytes=True)

        with pytest.raises(ValueError, match="non-negative"):
            transport.read_exact(0, max_bytes=-1)


class TestITransportListener:
    """Test suite for ITransportListener base contract and lifecycle."""

    def test_transport_listener_direct_instantiation__raises_type_error(self) -> None:
        """Verify ITransportListener cannot be instantiated directly due to abstract methods."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.ITransportListener()  # type: ignore[abstract]

    def test_transport_listener_abstract_methods__includes_local_port(self) -> None:
        """Verify ITransportListener requires local_port property."""

        assert "local_port" in contract.ITransportListener.__abstractmethods__

    def test_transport_listener_context_manager_scope__returns_self_and_closes_on_exit(self) -> None:
        """Verify context manager protocol returns self and closes listener upon exit."""

        listener = MemoryTransportListener(endpoint="memory://listener")

        with listener as active_listener:
            assert active_listener is listener
            assert active_listener.is_closed is False

        assert listener.is_closed is True

    def test_transport_listener_context_manager_scope__exception_raised__closes_on_exit(self) -> None:
        """Verify listener context manager guarantees close even when exception is raised."""

        listener = MemoryTransportListener(endpoint="memory://listener")

        with pytest.raises(RuntimeError, match="listener failure"):
            with listener:
                raise RuntimeError("listener failure")

        assert listener.is_closed is True


class TestTransportConfig:
    """Test suite for TransportConfig fail-fast validation invariants."""

    @pytest.mark.parametrize("bad_timeout", [float("nan"), float("inf"), float("-inf"), -1.0, 0.0, True])
    def test_transport_config_init__invalid_timeout__raises_value_error(
        self,
        bad_timeout: float | bool,
    ) -> None:
        """Verify TransportConfig rejects NaN, infinite, non-positive, and boolean timeouts."""

        with pytest.raises(ValueError, match="TransportConfig.timeout must be finite and positive"):
            contract.TransportConfig(
                kind="tcp",
                host="127.0.0.1",
                port=9000,
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                timeout=bad_timeout,
            )

    def test_transport_config_and_extension__connect_host_and_capabilities_contract(self) -> None:
        """Verify connect_host, render_client_connector signature, supported_runtimes, and @final capabilities."""

        cfg = contract.TransportConfig(
            kind="tcp",
            host="0.0.0.0",
            port=9000,
            options=contract.ParsedArguments(),
            options_type=contract.ParsedArguments,
            connect_host="10.0.0.5",
        )
        assert cfg.effective_connect_host == "10.0.0.5"

        sig = inspect.signature(contract.ITransportRuntime.render_client_connector)
        assert sig.parameters["host"].kind is inspect.Parameter.KEYWORD_ONLY
        assert sig.parameters["host"].default is None
        assert sig.parameters["port"].kind is inspect.Parameter.KEYWORD_ONLY
        assert sig.parameters["port"].default is None

        assert "supported_runtimes" in dir(contract.ITransportExtension)
        assert "supported_target_runtimes" not in dir(contract.ITransportExtension)
        assert getattr(contract.ITransportExtension.__dict__["capabilities"].__func__, "__final__", False) is True
