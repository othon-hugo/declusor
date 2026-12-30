"""Unit tests for SocketTransport wrapping socket doubles."""

import pytest

from declusor import config, testing, transport


def make_transport(sock: testing.DummySocket) -> transport.SocketTransport:
    """Helper to instantiate SocketTransport wrapping a typed DummySocket double."""

    return transport.SocketTransport(sock)


class TestSocketTransportLifecycle:
    """Tests for SocketTransport initialization, properties, and lifecycle management."""

    def test_socket_transport_init__open_socket__initializes_as_open(self) -> None:
        """Verify SocketTransport initializes with is_closed=False."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        assert not trans.is_closed

    def test_socket_transport_is_closed__open_and_closed__reports_correct_state(self) -> None:
        """Verify is_closed reflects the transport closure state."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        assert not trans.is_closed
        trans.close()
        assert trans.is_closed

    def test_socket_transport_timeout__getter_and_setter__delegates_to_socket(self) -> None:
        """Verify timeout getter and setter delegate directly to underlying socket."""

        sock = testing.DummySocket(timeout=1.0)
        trans = make_transport(sock)

        assert trans.timeout == 1.0

        trans.timeout = 5.0
        assert trans.timeout == 5.0
        assert sock.timeout == 5.0

    def test_socket_transport_peer_address__ip_port_tuple__formats_host_and_port(self) -> None:
        """Verify peer_address formats tuple endpoints as 'host:port'."""

        sock = testing.DummySocket(peer_name=("192.168.1.10", 8080))
        trans = make_transport(sock)

        assert trans.peer_address == "192.168.1.10:8080"

    def test_socket_transport_peer_address__string_peer__returns_string_representation(self) -> None:
        """Verify peer_address converts non-tuple endpoint representations to string."""

        sock = testing.DummySocket()
        sock.peer_name = "/var/run/declusor.sock"
        trans = make_transport(sock)

        assert trans.peer_address == "/var/run/declusor.sock"

    def test_socket_transport_peer_address__os_error__returns_unknown(self) -> None:
        """Verify peer_address catches OSError from getpeername and returns 'unknown'."""

        sock = testing.DummySocket()
        sock.getpeername_error = OSError("Transport endpoint is not connected")
        trans = make_transport(sock)

        assert trans.peer_address == "unknown"

    def test_socket_transport_close__open_transport__shuts_down_and_closes_socket(self) -> None:
        """Verify close invokes shutdown and close on the underlying socket."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        trans.close()

        assert trans.is_closed
        assert sock.shutdown_called
        assert sock.closed

    def test_socket_transport_close__repeated_calls__is_idempotent(self) -> None:
        """Verify repeated calls to close do not re-invoke socket shutdown or close."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        trans.close()
        trans.close()

        assert trans.is_closed
        assert sock.close_calls == 1

    def test_socket_transport_close__shutdown_or_close_os_error__suppresses_error(self) -> None:
        """Verify close suppresses OSErrors during socket shutdown and close."""

        sock = testing.DummySocket()
        sock.shutdown_error = OSError("shutdown error")
        sock.close_error = OSError("Close failure")
        trans = make_transport(sock)

        trans.close()

        assert trans.is_closed

    def test_socket_transport_context_manager__exit__closes_transport(self) -> None:
        """Verify context manager exit automatically closes the transport."""

        sock = testing.DummySocket()

        with make_transport(sock) as trans:
            assert not trans.is_closed

        assert trans.is_closed
        assert sock.closed


class TestSocketTransportRead:
    """Tests for SocketTransport read operations and exception mapping."""

    @pytest.mark.parametrize("max_bytes", [0, -1])
    def test_socket_transport_read__non_positive_limit__raises_value_error(self, max_bytes: int) -> None:
        """Reject non-positive read limits before calling the underlying socket."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        with pytest.raises(ValueError, match="max_bytes must be positive"):
            trans.read(max_bytes)

        assert sock.recv_calls == []

    def test_socket_transport_read__closed_transport__raises_connection_closed(self) -> None:
        """Verify read on a closed transport raises ConnectionClosed."""

        sock = testing.DummySocket()
        trans = make_transport(sock)
        trans.close()

        with pytest.raises(config.ConnectionClosed, match="Cannot read from closed transport"):
            trans.read(1024)

    def test_socket_transport_read__incoming_data__returns_received_bytes(self) -> None:
        """Verify read returns bytes received from socket."""

        sock = testing.DummySocket(incoming_bytes=b"hello transport")
        trans = make_transport(sock)

        data = trans.read(1024)

        assert data == b"hello transport"

    def test_socket_transport_read__eof__returns_empty_bytes(self) -> None:
        """Verify read returns empty bytes b'' when socket receives EOF."""

        sock = testing.DummySocket(incoming_bytes=b"")
        trans = make_transport(sock)

        assert trans.read(1024) == b""

    def test_socket_transport_read__timeout_error__raises_connection_timeout_error(self) -> None:
        """Verify TimeoutError during read is wrapped into ConnectionTimeoutError."""

        sock = testing.DummySocket()
        sock.recv_error = TimeoutError("timed out")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionTimeoutError, match="Socket read timed out") as exc_info:
            trans.read(1024)

        assert isinstance(exc_info.value.__cause__, TimeoutError)

    @pytest.mark.parametrize(
        "exc_type",
        [ConnectionResetError, ConnectionAbortedError, BrokenPipeError],
    )
    def test_socket_transport_read__disconnect_errors__closes_transport_and_raises_connection_closed(
        self,
        exc_type: type[OSError],
    ) -> None:
        """Verify disconnect OSErrors close the transport and raise ConnectionClosed."""

        sock = testing.DummySocket()
        sock.recv_error = exc_type("disconnected")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionClosed, match="Socket connection closed") as exc_info:
            trans.read(1024)

        assert trans.is_closed
        assert isinstance(exc_info.value.__cause__, exc_type)

    def test_socket_transport_read__os_error__raises_connection_error(self) -> None:
        """Verify general OSError during read is wrapped into ConnectionError."""

        sock = testing.DummySocket()
        sock.recv_error = OSError("generic I/O failure")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionError, match="Socket read error") as exc_info:
            trans.read(1024)

        assert isinstance(exc_info.value.__cause__, OSError)

    def test_socket_transport_read_exact__chunked_stream__accumulates_requested_bytes(self) -> None:
        """Verify read_exact accumulates discrete chunks until count is reached."""

        sock = testing.DummySocket()
        sock.feed_recv_chunks(b"123", b"4567", b"890")
        trans = make_transport(sock)

        result = trans.read_exact(10)

        assert result == b"1234567890"

    def test_socket_transport_read_exact__zero_count__returns_empty_bytes(self) -> None:
        """Verify read_exact(0) immediately returns b''."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        assert trans.read_exact(0) == b""

    def test_socket_transport_read_exact__negative_count__raises_value_error(self) -> None:
        """Verify read_exact rejects negative count with ValueError."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        with pytest.raises(ValueError, match="Count must be non-negative"):
            trans.read_exact(-1)

    def test_socket_transport_read_exact__premature_eof__raises_connection_closed(self) -> None:
        """Verify read_exact raises ConnectionClosed when EOF occurs before reading count bytes."""

        sock = testing.DummySocket(incoming_bytes=b"abc")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionClosed, match="Transport closed prematurely"):
            trans.read_exact(10)


class TestSocketTransportWrite:
    """Tests for SocketTransport write operations and exception mapping."""

    def test_socket_transport_write__closed_transport__raises_connection_closed(self) -> None:
        """Verify write on a closed transport raises ConnectionClosed."""

        sock = testing.DummySocket()
        trans = make_transport(sock)
        trans.close()

        with pytest.raises(config.ConnectionClosed, match="Cannot write to closed transport"):
            trans.write(b"data")

    def test_socket_transport_write__empty_bytes__is_noop_without_calling_sendall(self) -> None:
        """Verify write(b'') returns immediately without invoking sendall."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        trans.write(b"")

        assert sock.sendall_calls == []
        assert sock.sent_bytes == b""

    def test_socket_transport_write__valid_bytes__calls_sendall_with_data(self) -> None:
        """Verify write transmits full data byte buffer via sendall."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        trans.write(b"message payload")

        assert sock.sendall_calls == [b"message payload"]
        assert sock.sent_bytes == b"message payload"

    def test_socket_transport_write__timeout_error__raises_connection_timeout_error(self) -> None:
        """Verify TimeoutError during write is wrapped into ConnectionTimeoutError."""

        sock = testing.DummySocket()
        sock.sendall_error = TimeoutError("write timeout")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionTimeoutError, match="Socket write timed out") as exc_info:
            trans.write(b"payload")

        assert isinstance(exc_info.value.__cause__, TimeoutError)

    @pytest.mark.parametrize(
        "exc_type",
        [ConnectionResetError, ConnectionAbortedError, BrokenPipeError],
    )
    def test_socket_transport_write__disconnect_errors__closes_transport_and_raises_connection_closed(
        self,
        exc_type: type[OSError],
    ) -> None:
        """Verify disconnect OSErrors during write close the transport and raise ConnectionClosed."""

        sock = testing.DummySocket()
        sock.sendall_error = exc_type("write disconnected")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionClosed, match="Socket connection closed") as exc_info:
            trans.write(b"payload")

        assert trans.is_closed
        assert isinstance(exc_info.value.__cause__, exc_type)

    def test_socket_transport_write__os_error__raises_connection_error(self) -> None:
        """Verify general OSError during write is wrapped into ConnectionError."""

        sock = testing.DummySocket()
        sock.sendall_error = OSError("write hardware fault")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionError, match="Socket write error") as exc_info:
            trans.write(b"payload")

        assert isinstance(exc_info.value.__cause__, OSError)


class TestSocketTransportEdgeCases:
    """Tests for None socket guard, invalid timeouts, and cached endpoints after disconnect."""

    def test_socket_transport_init__none_socket__raises_value_error(self) -> None:
        """Reject None socket during SocketTransport initialization."""

        with pytest.raises((TypeError, ValueError)):
            transport.SocketTransport(None)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_timeout", [float("nan"), float("inf"), float("-inf"), -1.0, True])
    def test_socket_transport_timeout__invalid_value__raises(self, bad_timeout: float) -> None:
        """Reject NaN, inf, negative, and bool timeout values."""

        sock = testing.DummySocket()
        trans = make_transport(sock)

        with pytest.raises((TypeError, ValueError)):
            trans.timeout = bad_timeout

    def test_socket_transport_timeout__closed_or_os_error__handles_safely(self) -> None:
        """Return None on closed socket timeout read and raise domain errors on closed/OSError updates."""

        sock = testing.DummySocket()
        trans = make_transport(sock)
        trans.timeout = 2.0
        trans.close()

        assert trans.timeout is None
        with pytest.raises(config.ConnectionClosed):
            trans.timeout = 1.0

        err_sock = testing.DummySocket()
        err_sock.gettimeout_error = OSError("bad fd")
        err_trans = make_transport(err_sock)
        with pytest.raises(config.ConnectionError, match="Failed to read socket timeout"):
            _ = err_trans.timeout

        err_sock.settimeout_error = OSError("bad fd")
        with pytest.raises(config.ConnectionError, match="Failed to set socket timeout"):
            err_trans.timeout = 3.0

    def test_socket_transport_endpoints__preserved_after_connection_reset(self) -> None:
        """Cached peer_address and local_address remain readable after ConnectionResetError closes socket."""

        sock = testing.DummySocket(peer_name=("10.0.0.2", 5555), sock_name=("10.0.0.1", 4444))
        trans = make_transport(sock)
        assert trans.peer_address == "10.0.0.2:5555"
        assert trans.local_address == "10.0.0.1:4444"

        sock.recv_error = ConnectionResetError("reset")
        sock.getpeername_error = OSError("not connected")
        sock.getsockname_error = OSError("not connected")

        with pytest.raises(config.ConnectionClosed):
            trans.read(16)

        assert trans.is_closed
        assert trans.peer_address == "10.0.0.2:5555"
        assert trans.local_address == "10.0.0.1:4444"

    def test_socket_transport_read_and_write__blocking_io_error_with_zero_timeout__raises_connection_timeout_error(self) -> None:
        """Translate BlockingIOError to ConnectionTimeoutError under non-blocking timeout=0.0."""

        sock = testing.DummySocket(timeout=0.0)
        sock.recv_error = BlockingIOError("Resource temporarily unavailable")
        sock.sendall_error = BlockingIOError("Resource temporarily unavailable")
        trans = make_transport(sock)

        with pytest.raises(config.ConnectionTimeoutError, match="Socket read timed out") as read_exc:
            trans.read(64)
        assert isinstance(read_exc.value.__cause__, BlockingIOError)

        with pytest.raises(config.ConnectionTimeoutError, match="Socket write timed out") as write_exc:
            trans.write(b"payload")
        assert isinstance(write_exc.value.__cause__, BlockingIOError)

    def test_socket_transport__concurrent_read_write_and_close__is_thread_safe(self) -> None:
        """Concurrent read, write, timeout access, and close do not raise unexpected errors."""

        import threading

        sock = testing.DummySocket(incoming_bytes=b"x" * 1024, timeout=0.5)
        trans = make_transport(sock)
        unexpected_errors: list[BaseException] = []

        def reader() -> None:
            try:
                for _ in range(50):
                    trans.read(16)
            except (config.ConnectionClosed, config.ConnectionTimeoutError):
                return
            except BaseException as exc:
                unexpected_errors.append(exc)

        def writer() -> None:
            try:
                for _ in range(50):
                    trans.write(b"y" * 16)
                    _ = trans.timeout
            except (config.ConnectionClosed, config.ConnectionTimeoutError):
                return
            except BaseException as exc:
                unexpected_errors.append(exc)

        def closer() -> None:
            try:
                trans.close()
                trans.close()
            except BaseException as exc:
                unexpected_errors.append(exc)

        threads = [
            threading.Thread(target=reader, daemon=True),
            threading.Thread(target=writer, daemon=True),
            threading.Thread(target=closer, daemon=True),
        ]

        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=2.0)
            assert not thread.is_alive()

        assert unexpected_errors == []
        assert trans.is_closed
