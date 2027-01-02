"""Unit tests verifying DummyTransport and MemoryTransport duplex streaming."""

import pytest

from declusor import config, testing


class TestDummyTransport:
    """Verify behavior of the DummyTransport double."""

    def test_read_and_write_recording(self) -> None:
        """Ensure DummyTransport replays incoming data and records outgoing writes."""

        transport = testing.DummyTransport(incoming_data=b"hello from server")
        assert not transport.is_closed
        assert transport.peer_address == "127.0.0.1:54321"

        read_data = transport.read(4096)
        assert read_data == b"hello from server"

        transport.write(b"ack")
        assert transport.written_bytes == b"ack"
        assert transport.write_history == [b"ack"]

    def test_push_incoming_data_dynamically(self) -> None:
        """Ensure push_incoming enqueues additional bytes for subsequent reads."""

        transport = testing.DummyTransport()
        transport.push_incoming(b"chunk1")
        transport.push_incoming(b"chunk2")

        assert transport.read(6) == b"chunk1"
        assert transport.read(6) == b"chunk2"

    def test_simulated_errors(self) -> None:
        """Ensure simulated read and write errors fire on the next invocation."""

        transport = testing.DummyTransport()

        transport.simulate_error_on_next_write(config.ConnectionError("Simulated write failure"))
        with pytest.raises(config.ConnectionError, match="Simulated write failure"):
            transport.write(b"fail")

        transport.simulate_error_on_next_read(config.ConnectionTimeoutError("Simulated read timeout"))
        with pytest.raises(config.ConnectionTimeoutError, match="Simulated read timeout"):
            transport.read()

    def test_close_and_lifecycle(self) -> None:
        """Ensure close() marks transport closed and rejects operations."""

        transport = testing.DummyTransport()
        transport.close()

        assert transport.is_closed

        with pytest.raises(config.ConnectionClosed):
            transport.write(b"data")

    def test_read_invalid_max_bytes__raises_type_or_value_error(self) -> None:
        """Ensure DummyTransport.read rejects non-int, bool, or non-positive max_bytes."""

        transport = testing.DummyTransport(incoming_data=b"abc")

        with pytest.raises(TypeError):
            transport.read(True)

        with pytest.raises(ValueError):
            transport.read(0)

        with pytest.raises(ValueError):
            transport.read(-5)

    def test_timeout_setter_invalid__raises_value_error(self) -> None:
        """Ensure DummyTransport.timeout rejects negative or non-finite values."""

        transport = testing.DummyTransport()
        transport.timeout = 0.0
        assert transport.timeout == 0.0

        with pytest.raises(ValueError):
            transport.timeout = -1.0

        with pytest.raises(ValueError):
            transport.timeout = float("nan")


class TestMemoryTransport:
    """Verify in-memory bidirectional duplex transport communication."""

    def test_duplex_communication(self) -> None:
        """Ensure client and server endpoints communicate bidirectionally in memory."""

        client, server = testing.create_memory_transport_pair()
        try:
            assert client.peer_address == "memory://server"
            assert server.peer_address == "memory://client"

            client.write(b"ping from client")
            received_server = server.read(4096)
            assert received_server == b"ping from client"

            server.write(b"pong from server")
            received_client = client.read(4096)
            assert received_client == b"pong from server"
        finally:
            client.close()
            server.close()

    def test_fragmented_streaming_and_read_exact(self) -> None:
        """Ensure multi-chunk stream delivery satisfies read_exact."""

        client, server = testing.create_memory_transport_pair()
        try:
            client.write(b"Part1-")
            client.write(b"Part2-")
            client.write(b"Part3")

            exact = server.read_exact(17)
            assert exact == b"Part1-Part2-Part3"
        finally:
            client.close()
            server.close()

    def test_eof_on_peer_close(self) -> None:
        """Ensure closing one endpoint signals EOF (b'') to the other endpoint."""

        client, server = testing.create_memory_transport_pair()

        client.write(b"final data")
        client.close()

        assert server.read(4096) == b"final data"
        assert server.read(4096) == b""

        with pytest.raises(config.ConnectionClosed):
            server.read_exact(1)

        server.close()

    def test_read_timeout_on_empty_buffer(self) -> None:
        """Ensure read raises ConnectionTimeoutError when timeout expires on empty buffer."""

        client, server = testing.create_memory_transport_pair()
        try:
            client.timeout = 0.05
            with pytest.raises(config.ConnectionTimeoutError):
                client.read(4096)
        finally:
            client.close()
            server.close()

    def test_write_on_closed_transport_raises(self) -> None:
        """Ensure writing to a closed transport raises ConnectionClosed."""

        client, server = testing.create_memory_transport_pair()
        client.close()
        server.close()

        with pytest.raises(config.ConnectionClosed):
            client.write(b"data")

    def test_write_after_peer_closed__raises_connection_closed(self) -> None:
        """Ensure writing when the peer endpoint has closed raises ConnectionClosed."""

        client, server = testing.create_memory_transport_pair()
        server.close()

        with pytest.raises(config.ConnectionClosed, match="peer has closed"):
            client.write(b"orphaned")

        with pytest.raises(config.ConnectionClosed):
            client.establish()

        client.close()

        with pytest.raises(config.ConnectionClosed):
            client.establish()

    def test_read_invalid_max_bytes_and_timeout_validation(self) -> None:
        """Ensure MemoryTransport validates max_bytes and timeout values."""

        client, server = testing.create_memory_transport_pair()
        try:
            with pytest.raises(TypeError):
                client.read(False)

            with pytest.raises(ValueError):
                client.read(0)

            with pytest.raises(ValueError):
                client.timeout = -0.1

            client.timeout = 0.0
            assert client.timeout == 0.0
        finally:
            client.close()
            server.close()


class TestMemoryTransportListener:
    """Verify accept flow and lifecycle of MemoryTransportListener."""

    def test_enqueue_and_accept_pairing(self) -> None:
        """Ensure create_client creates a paired transport accepted by listener."""

        listener = testing.MemoryTransportListener("memory://custom-endpoint")
        try:
            assert listener.local_endpoint == "memory://custom-endpoint"
            assert not listener.is_closed

            client = listener.create_client()
            server = listener.accept(timeout=1.0)
            try:
                client.write(b"client hello")
                assert server.read(4096) == b"client hello"

                server.write(b"server reply")
                assert client.read(4096) == b"server reply"
            finally:
                client.close()
                server.close()
        finally:
            listener.close()
            assert listener.is_closed

    def test_accept_timeout_on_empty_queue(self) -> None:
        """Ensure accept raises ConnectionTimeoutError when timeout expires with no clients."""

        listener = testing.MemoryTransportListener()
        try:
            with pytest.raises(config.ConnectionTimeoutError):
                listener.accept(timeout=0.05)
        finally:
            listener.close()

    def test_accept_on_closed_listener_raises_connection_closed(self) -> None:
        """Ensure accept on closed listener raises ConnectionClosed."""

        listener = testing.MemoryTransportListener()
        listener.close()

        with pytest.raises(config.ConnectionClosed, match="Cannot accept on closed listener"):
            listener.accept()

    def test_close_idempotency(self) -> None:
        """Ensure close() can be called repeatedly without raising."""

        listener = testing.MemoryTransportListener()
        listener.close()
        listener.close()

        assert listener.is_closed


class TestDummyEntryPointAndTransportLayer:
    """Verify DummyEntryPoint and DummyTransportLayer test doubles."""

    def test_dummy_entry_point__returns_target_or_raises_configured_error(self) -> None:
        """DummyEntryPoint returns its target, raises load_error, or fails without a target."""

        ep = testing.DummyEntryPoint(name="ok", target=123)
        assert ep.name == "ok"
        assert ep.load() == 123

        failing = testing.DummyEntryPoint[int](name="bad", load_error=ImportError("boom"))
        with pytest.raises(ImportError, match="boom"):
            failing.load()

        empty = testing.DummyEntryPoint[int](name="empty")
        with pytest.raises(RuntimeError, match="no target configured"):
            empty.load()

    def test_dummy_transport_layer__records_calls_and_applies_transforms(self) -> None:
        """DummyTransportLayer records establish/read/write calls and transforms bytes."""

        raw = testing.DummyTransport(incoming_data=b"abc")
        layer = testing.DummyTransportLayer(
            raw,
            read_transform=lambda b: b.upper(),
            write_transform=lambda b: b[::-1],
        )

        layer.establish()
        assert layer.establish_calls == 1
        assert raw.establish_called is True

        assert layer.read(3) == b"ABC"
        assert layer.read_calls == [3]

        layer.write(b"xyz")
        assert layer.write_calls == [b"xyz"]
        assert raw.written_bytes == b"zyx"


class TestSubclassStateIsolation:
    """Verify __init_subclass__ isolates mutable class-level tracking state across subclasses."""

    def test_dummy_implant_and_transport__subclass_state_is_isolated(self) -> None:
        """Mutating one subclass tracking list never leaks into sibling or parent classes."""

        class _ImplantA(testing.DummyImplant):
            name = "iso_implant_a"

        class _ImplantB(testing.DummyImplant):
            name = "iso_implant_b"

        _ImplantA.received_client_connectors.append("def _connect(): pass")
        assert _ImplantB.received_client_connectors == []

        class _TxA(testing.DummyTransportExtension):
            name = "iso_tx_a"

        class _TxB(testing.DummyTransportExtension):
            name = "iso_tx_b"

        _TxA.validation_error = ValueError("bad")
        assert _TxB.validation_error is None

    def test_dummy_transport_runtime__default_connectors__support_upgrade_and_host_port(self) -> None:
        """Default DummyTransportRuntime connectors accept sock=None and interpolate host/port."""

        import inspect

        tx_cfg = testing.create_dummy_transport_config(host="0.0.0.0", port=7777, connect_host="10.0.0.9")
        runtime = testing.DummyTransportExtension.build_runtime(tx_cfg)

        py_connector = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)
        namespace: dict[str, object] = {}
        exec(compile(py_connector, "<dummy-py-connector>", "exec"), namespace)
        connect_fn = namespace["_connect"]
        assert callable(connect_fn)
        sig = inspect.signature(connect_fn)
        assert len(sig.parameters) == 1
        assert "10.0.0.9" in py_connector
        assert "7777" in py_connector

        py_override = runtime.render_client_connector(config.TargetRuntime.PYTHON.value, host="127.0.0.2", port=8888)
        assert "127.0.0.2" in py_override
        assert "8888" in py_override

        bash_connector = runtime.render_client_connector(config.TargetRuntime.BASH.value, host="127.0.0.2", port=8888)
        assert "/dev/tcp/127.0.0.2/8888" in bash_connector
        assert "true >&3" in bash_connector

    def test_dummy_transport_runtime__wrap_transport__propagates_timeout_only_when_configured(self) -> None:
        """DummyTransportRuntime.wrap_transport sets timeout when configured and preserves existing otherwise."""

        timed_tx = testing.DummyTransport()
        timed_tx.timeout = 1.0
        testing.DummyTransportRuntime(timeout=3.25).wrap_transport(timed_tx)
        assert timed_tx.timeout == 3.25

        untimed_tx = testing.DummyTransport()
        untimed_tx.timeout = 1.5
        testing.DummyTransportRuntime(timeout=None).wrap_transport(untimed_tx)
        assert untimed_tx.timeout == 1.5
