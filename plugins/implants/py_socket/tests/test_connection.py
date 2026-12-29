"""Unit tests verifying PySocketConnection TLV protocol frames, handshake, and errors."""

import importlib.util
import json
import struct
import sys

import pytest
from declusor import config, contract, testing, util

import declusor_py_socket as py_socket


def _make_metadata_frame(magic: bytes | None = None, version: list[int] | None = None) -> bytes:
    meta_dict = {
        "version": version or list(sys.version_info[:3]),
        "magic": (magic or importlib.util.MAGIC_NUMBER).hex(),
        "platform": sys.platform,
        "implementation": "CPython",
    }

    encoded = json.dumps(meta_dict).encode("utf-8")

    return struct.pack(">BI", config.ChannelType.STDOUT, len(encoded)) + encoded


class TestPySocketConnectionLifecycle:
    """Tests for PySocketConnection lifecycle transitions and property accessors."""

    def test_handshake__oversized_metadata_frame__rejects_before_reading_body(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Reject oversized metadata using its header before consuming the body."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, 5) + b"12345")
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store, max_tlv_frame_size=4)

        with pytest.raises(config.ConnectionHandshakeError, match="Invalid client runtime metadata"):
            conn.handshake()

        assert dummy_trans.write_history == []
        assert list(dummy_trans._incoming) == [b"12345"]

    def test_handshake__non_stdout_metadata_channel__closes_connection(self, dummy_file_store: testing.DummyImplantFileStore) -> None:
        """Reject metadata frames sent on a channel other than STDOUT."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDERR, 2) + b"{}")
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store)

        with pytest.raises(config.ConnectionHandshakeError, match="Invalid client runtime metadata"):
            conn.handshake()

        assert conn.state == contract.ConnectionState.CLOSED
        assert dummy_trans.is_closed

    def test_handshake__malformed_json_metadata__closes_connection(self, dummy_file_store: testing.DummyImplantFileStore) -> None:
        """Reject malformed JSON metadata cleanly and close transport."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, 7) + b"{broken")
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store)

        with pytest.raises(config.ConnectionHandshakeError, match="Invalid client runtime metadata"):
            conn.handshake()

        assert conn.state == contract.ConnectionState.CLOSED
        assert dummy_trans.is_closed

    def test_handshake__when_successful_and_bytecode_compatible__transitions_to_connected(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify PySocketConnection transmits marshaled libraries when client bytecode is compatible."""

        dummy_trans = testing.DummyTransport()
        ack = b"\xab" * 32
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store, expected_ack=ack)

        meta = _make_metadata_frame()
        dummy_trans.push_incoming(meta + ack)
        conn.handshake()

        assert conn.state == contract.ConnectionState.CONNECTED
        assert conn.is_bytecode_compatible is True
        assert conn.client_runtime is not None

        raw_libraries = b"\n\n".join(dummy_file_store.load_all_libraries().values())
        expected_libraries = util.lang.python.compile_and_serialize(raw_libraries.decode("utf-8"), "<libraries>")
        expected_libraries_frame = struct.pack(">BI", config.ChannelType.STDIN, len(expected_libraries)) + expected_libraries
        assert dummy_trans.write_history == [expected_libraries_frame]

    def test_handshake__establishes_transport_before_plugin_protocol(self, dummy_file_store: testing.DummyImplantFileStore) -> None:
        """Establish the transport before sending or reading plugin handshake frames."""

        dummy_trans = testing.DummyTransport()
        ack = b"\xab" * 32
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store, expected_ack=ack)
        dummy_trans.push_incoming(_make_metadata_frame() + ack)

        conn.handshake()

        assert dummy_trans.establish_called is True

    def test_handshake__transport_establishment_failure__closes_connection(self, dummy_file_store: testing.DummyImplantFileStore) -> None:
        """Close the connection when a transport layer cannot establish its session."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.simulate_error_on_establish(config.ConnectionError("transport negotiation failed"))
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store)

        with pytest.raises(config.ConnectionHandshakeError, match="Failed establishing transport session"):
            conn.handshake()

        assert conn.is_closed
        assert dummy_trans.is_closed

    def test_handshake__when_bytecode_incompatible__transmits_source_libraries(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify PySocketConnection transmits UTF-8 source libraries when bytecode is incompatible."""

        dummy_trans = testing.DummyTransport()
        ack = b"\xab" * 32
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store, expected_ack=ack)

        mismatched_magic = b"\x00\x00\x00\x00"
        meta = _make_metadata_frame(magic=mismatched_magic)
        dummy_trans.push_incoming(meta + ack)
        conn.handshake()

        assert conn.state == contract.ConnectionState.CONNECTED
        assert conn.is_bytecode_compatible is False

        raw_libraries = b"\n\n".join(dummy_file_store.load_all_libraries().values())
        expected_libraries_frame = struct.pack(">BI", config.ChannelType.STDIN, len(raw_libraries)) + raw_libraries
        assert dummy_trans.write_history == [expected_libraries_frame]

    def test_handshake__after_initialization__resets_active_commands_and_is_idle(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify that completing handshake resets active commands and leaves connection idle."""

        dummy_trans = testing.DummyTransport()
        ack = b"\xab" * 32
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store, expected_ack=ack)

        meta = _make_metadata_frame()
        dummy_trans.push_incoming(meta + ack)
        conn.handshake()

        assert conn.state == contract.ConnectionState.CONNECTED
        assert conn.is_idle is True
        assert conn._active_commands == 0

    def test_handshake__when_already_connected__raises_connection_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify handshake raises ConnectionError when connection is already connected."""

        dummy_trans = testing.DummyTransport()
        ack = b"\xab" * 32
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store, expected_ack=ack)

        meta = _make_metadata_frame()
        dummy_trans.push_incoming(meta + ack)
        conn.handshake()

        with pytest.raises(config.ConnectionError, match="Connection is already initialized"):
            conn.handshake()

    def test_handshake__when_connection_is_closed__raises_connection_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify handshake raises ConnectionError when connection is already closed."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn.close()

        with pytest.raises(config.ConnectionError, match="Cannot initialize a closed connection"):
            conn.handshake()

    def test_handshake__when_ack_is_corrupted__raises_connection_handshake_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify handshake raises ConnectionHandshakeError when client ACK does not match expected hash."""

        dummy_trans = testing.DummyTransport()
        expected_ack = b"\xaa" * 32
        corrupted_ack = b"\xbb" * 32
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store, expected_ack=expected_ack)

        meta = _make_metadata_frame()
        dummy_trans.push_incoming(meta + corrupted_ack)

        with pytest.raises(config.ConnectionHandshakeError, match="Invalid client ACK during session initialization"):
            conn.handshake()

    def test_handshake__when_metadata_transport_fails__raises_connection_handshake_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify handshake raises ConnectionHandshakeError when reading metadata frame fails."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.simulate_error_on_next_read(config.ConnectionError("read metadata failed"))
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)

        with pytest.raises(config.ConnectionHandshakeError, match="Failed reading client runtime metadata"):
            conn.handshake()

    def test_handshake__when_ack_transport_fails__raises_connection_handshake_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify handshake raises ConnectionHandshakeError when reading ACK fails."""

        class FailingAckTransport(testing.DummyTransport):
            def write(self, data: bytes, /) -> None:
                super().write(data)
                self.simulate_error_on_next_read(config.ConnectionError("read ACK failed"))

        trans = FailingAckTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(trans, renderer, dummy_file_store)

        meta = _make_metadata_frame()
        trans.push_incoming(meta)

        with pytest.raises(config.ConnectionHandshakeError, match="Failed waiting for client ACK"):
            conn.handshake()

    def test_close__repeated_calls__is_idempotent(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify closing PySocketConnection multiple times is idempotent and closes transport."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)

        conn.close()
        conn.close()

        assert conn.state == contract.ConnectionState.CLOSED
        assert dummy_trans.is_closed is True

    def test_context_manager__closes_connection_on_exit(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify context manager automatically invokes close upon scope exit."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)

        with conn as active_conn:
            assert active_conn is conn
            assert active_conn.state == contract.ConnectionState.CREATED

        assert conn.state == contract.ConnectionState.CLOSED
        assert dummy_trans.is_closed is True

    def test_properties__renderer_and_timeout__delegate_correctly(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify renderer, profile, and timeout property accessors and mutators."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store, timeout=1.5)

        assert conn.renderer is renderer
        assert conn.timeout == 1.5
        assert dummy_trans.timeout == 1.5

        conn.timeout = 3.0
        assert conn.timeout == 3.0
        assert dummy_trans.timeout == 3.0


class TestPySocketConnectionIO:
    """Tests for PySocketConnection read and write operations."""

    def test_write__oversized_frame__raises_before_transport_write(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Reject oversized outgoing payloads before constructing a transport frame."""

        dummy_trans = testing.DummyTransport()
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store, max_tlv_frame_size=4)
        conn._state = contract.ConnectionState.CONNECTED

        with pytest.raises(ValueError, match="exceeds maximum limit"):
            conn.write(b"12345")

        assert dummy_trans.write_history == []

    def test_read__oversized_frame__closes_before_reading_body(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Reject oversized response payloads before reading their bodies and close the connection."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, 5) + b"12345")
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store, max_tlv_frame_size=4)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")

        with pytest.raises(config.ConnectionClosed, match="exceeds maximum limit"):
            list(conn.read())

        assert conn.is_closed
        assert dummy_trans.is_closed
        assert list(dummy_trans._incoming) == [b"12345"]

    def test_write__sends_tlv_frame(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify write transmits data encapsulated in a 5-byte TLV frame on the STDIN bus."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED

        conn.write(b"data")

        expected_frame = struct.pack(">BI", config.ChannelType.STDIN, 4) + b"data"
        assert dummy_trans.written_bytes == expected_frame
        assert dummy_trans.write_history == [expected_frame]

    def test_write_frame__with_custom_channel__sends_custom_channel_in_tlv_frame(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify write_frame transmits custom channel identifier in 5-byte TLV frame."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED

        conn.write_frame(config.ChannelType.SIGNAL, b"data")

        expected_frame = struct.pack(">BI", config.ChannelType.SIGNAL, 4) + b"data"
        assert dummy_trans.written_bytes == expected_frame
        assert dummy_trans.write_history == [expected_frame]

    def test_write__when_connection_is_created__raises_connection_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify write on CREATED connection raises ConnectionError before handshake."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)

        with pytest.raises(config.ConnectionError, match="Cannot perform I/O on connection that is not connected"):
            conn.write(b"data")

    def test_write__when_connection_is_closed__raises_connection_closed(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify write on closed connection raises ConnectionClosed."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn.close()

        with pytest.raises(config.ConnectionClosed, match="Connection is closed"):
            conn.write(b"data")

    def test_write__when_transport_fails__translates_to_connection_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify write translates transport write failure to domain ConnectionError."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.simulate_error_on_next_write(config.ConnectionError("socket write failure"))
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED

        with pytest.raises(config.ConnectionError, match="Failed to write to connection"):
            conn.write(b"data")

    def test_write__when_transport_closes_or_times_out__preserves_specific_exception(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Preserve ConnectionClosed and ConnectionTimeoutError semantics on write."""

        closed_trans = testing.DummyTransport()
        closed_trans.simulate_error_on_next_write(config.ConnectionClosed("peer gone"))
        closed_conn = py_socket.PySocketConnection(closed_trans, py_socket.PySocketRenderer(), dummy_file_store)
        closed_conn._state = contract.ConnectionState.CONNECTED

        with pytest.raises(config.ConnectionClosed):
            closed_conn.write(b"data")

        assert closed_conn.is_closed

        timeout_trans = testing.DummyTransport()
        timeout_trans.simulate_error_on_next_write(config.ConnectionTimeoutError("write timeout"))
        timeout_conn = py_socket.PySocketConnection(timeout_trans, py_socket.PySocketRenderer(), dummy_file_store)
        timeout_conn._state = contract.ConnectionState.CONNECTED

        with pytest.raises(config.ConnectionTimeoutError):
            timeout_conn.write(b"data")

    def test_write__when_transport_closes_on_timeout_or_error__closes_connection(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """When underlying transport fails closed on write timeout or error, connection transitions to CLOSED."""

        class _ClosingWriteTransport(testing.DummyTransport):
            def __init__(self, error: Exception) -> None:
                super().__init__()
                self._error = error

            def write(self, data: bytes, /) -> None:
                del data
                self.close()
                raise self._error

        timeout_trans = _ClosingWriteTransport(config.ConnectionTimeoutError("write timed out"))
        timeout_conn = py_socket.PySocketConnection(timeout_trans, py_socket.PySocketRenderer(), dummy_file_store)
        timeout_conn._state = contract.ConnectionState.CONNECTED

        with pytest.raises(config.ConnectionTimeoutError, match="write timed out"):
            timeout_conn.write(b"cmd")

        assert timeout_conn.is_closed is True

        error_trans = _ClosingWriteTransport(config.ConnectionError("cipher write error"))
        error_conn = py_socket.PySocketConnection(error_trans, py_socket.PySocketRenderer(), dummy_file_store)
        error_conn._state = contract.ConnectionState.CONNECTED

        with pytest.raises(config.ConnectionError, match="cipher write error"):
            error_conn.write(b"cmd")

        assert error_conn.is_closed is True

    def test_read__when_connection_is_created__raises_connection_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read on CREATED connection raises ConnectionError before handshake."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)

        with pytest.raises(config.ConnectionError, match="Cannot perform I/O on connection that is not connected"):
            list(conn.read())

    def test_read__streams_stdout_chunks_until_process_exit(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read streams STDOUT chunks and terminates at PROCESS_EXIT frame."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")

        frame1 = struct.pack(">BI", config.ChannelType.STDOUT, 6) + b"hello "
        frame2 = struct.pack(">BI", config.ChannelType.STDOUT, 5) + b"world"
        exit_frame = struct.pack(">BI", config.ChannelType.PROCESS_EXIT, 0)
        dummy_trans.push_incoming(frame1 + frame2 + exit_frame)

        chunks = list(conn.read())

        assert chunks == [b"hello ", b"world"]

    def test_read__when_connection_is_idle__returns_empty(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read returns immediately without blocking when no active commands are queued."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED

        assert list(conn.read()) == []

    def test_read__streams_stderr_chunks(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read yields STDERR chunks alongside STDOUT chunks."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")

        err_frame = struct.pack(">BI", config.ChannelType.STDERR, 13) + b"error payload"
        exit_frame = struct.pack(">BI", config.ChannelType.PROCESS_EXIT, 0)
        dummy_trans.push_incoming(err_frame + exit_frame)

        chunks = list(conn.read())

        assert chunks == [b"error payload"]

    def test_read__when_exit_frame_has_payload__consumes_stream_cleanly(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read consumes any payload attached to PROCESS_EXIT frame before terminating."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")

        out_frame = struct.pack(">BI", config.ChannelType.STDOUT, 4) + b"done"
        exit_payload = b"exit code 0\n"
        exit_frame = struct.pack(">BI", config.ChannelType.PROCESS_EXIT, len(exit_payload)) + exit_payload
        dummy_trans.push_incoming(out_frame + exit_frame)

        chunks = list(conn.read())

        assert chunks == [b"done"]
        # All incoming bytes must have been consumed
        assert dummy_trans.read() == b""

    def test_read__when_connection_is_closed__raises_connection_closed(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read on closed connection raises ConnectionClosed."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn.close()

        with pytest.raises(config.ConnectionClosed, match="Connection is closed"):
            list(conn.read())

    def test_read__when_transport_interrupted__raises_connection_closed(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read translates transport connection error into ConnectionClosed."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")
        dummy_trans.simulate_error_on_next_read(config.ConnectionError("peer disconnected"))

        with pytest.raises(config.ConnectionClosed, match="Connection interrupted during read"):
            list(conn.read())

    def test_read__when_transport_times_out__propagates_timeout_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Verify read propagates ConnectionTimeoutError directly."""

        dummy_trans = testing.DummyTransport()
        renderer = py_socket.PySocketRenderer()
        conn = py_socket.PySocketConnection(dummy_trans, renderer, dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")
        dummy_trans.simulate_error_on_next_read(config.ConnectionTimeoutError("read timeout"))

        with pytest.raises(config.ConnectionTimeoutError, match="read timeout"):
            list(conn.read())

    def test_read__timeout_before_first_header_byte__restores_active_command_for_retry(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Timeout before any header byte restores active_commands so a retry reads the response."""

        dummy_trans = testing.DummyTransport()
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store)
        conn._state = contract.ConnectionState.CONNECTED
        conn.write(b"cmd")
        dummy_trans.simulate_error_on_next_read(config.ConnectionTimeoutError("header timeout"))

        with pytest.raises(config.ConnectionTimeoutError, match="header timeout"):
            list(conn.read())

        assert not conn.is_closed
        assert not conn.is_idle

        out_frame = struct.pack(">BI", config.ChannelType.STDOUT, 2) + b"ok"
        exit_frame = struct.pack(">BI", config.ChannelType.PROCESS_EXIT, 0)
        dummy_trans.push_incoming(out_frame + exit_frame)
        assert list(conn.read()) == [b"ok"]
        assert conn.is_idle

    def test_read__timeout_mid_frame__closes_connection_fail_closed(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Timeout while reading a frame payload after its header closes the connection."""

        class _TimeoutOnSecondRead(testing.DummyTransport):
            def __init__(self) -> None:
                super().__init__()
                self._calls = 0

            def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
                self._calls += 1
                if self._calls == 2:
                    raise config.ConnectionTimeoutError("payload timeout")
                return super().read(max_bytes)

        timeout_trans = _TimeoutOnSecondRead()
        timeout_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, 8))
        mid_conn = py_socket.PySocketConnection(timeout_trans, py_socket.PySocketRenderer(), dummy_file_store)
        mid_conn._state = contract.ConnectionState.CONNECTED
        mid_conn.write(b"cmd")

        with pytest.raises(config.ConnectionTimeoutError, match="payload timeout"):
            list(mid_conn.read())

        assert mid_conn.is_closed

    def test_init__bool_max_tlv_frame_size__raises_type_error(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Reject boolean max_tlv_frame_size fail-fast with TypeError."""

        with pytest.raises(TypeError, match="integer"):
            py_socket.PySocketConnection(
                testing.DummyTransport(),
                py_socket.PySocketRenderer(),
                dummy_file_store,
                max_tlv_frame_size=True,
            )

    def test_handshake__oversized_metadata_frame__closes_and_raises(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Metadata TLV frames larger than 64 KiB are rejected fail-closed during handshake."""

        dummy_trans = testing.DummyTransport()
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, 70000))
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store)

        with pytest.raises(config.ConnectionHandshakeError):
            conn.handshake()

        assert conn.is_closed

    def test_handshake__deeply_nested_metadata_json__closes_and_raises(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Deeply nested JSON triggering RecursionError closes connection and raises ConnectionHandshakeError."""

        payload = b"[" * 2000 + b"]" * 2000
        dummy_trans = testing.DummyTransport()
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, len(payload)) + payload)
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store)

        with pytest.raises(config.ConnectionHandshakeError):
            conn.handshake()

        assert conn.is_closed

    def test_metadata__strips_terminal_control_sequences(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """Untrusted client metadata strips ANSI/OSC-52 escape sequences before display."""

        dummy_trans = testing.DummyTransport()
        meta_json = json.dumps(
            {
                "implementation": "CPython\x1b]52;c;ZXZpbA==\x07",
                "version": ["3\x9b31m", 12, 0],
                "magic": "00000000",
            }
        ).encode("utf-8")
        ack = b"\xab" * 32
        dummy_trans.push_incoming(struct.pack(">BI", config.ChannelType.STDOUT, len(meta_json)) + meta_json + ack)
        conn = py_socket.PySocketConnection(dummy_trans, py_socket.PySocketRenderer(), dummy_file_store, expected_ack=ack)
        conn.handshake()

        py_runtime = conn.metadata["Python Runtime"]
        assert "\x1b" not in py_runtime
        assert "\x07" not in py_runtime
        assert "\x9b" not in py_runtime
