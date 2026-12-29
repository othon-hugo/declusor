"""Unit tests verifying ShellSocketConnection nonce-delimited streaming and handshake."""

import threading
import time
from pathlib import Path

import pytest
from declusor import config, contract, testing

import declusor_shell_socket as shell_socket

from .conftest import ShellConnectionFactory


class TestShellSocketConnectionLifecycle:
    """Tests for ShellSocketConnection lifecycle transitions, handshake, and configuration."""

    def test_connection_state__transitions_through_lifecycle(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify connection lifecycle transitions: CREATED -> CONNECTED -> CLOSED."""

        trans = testing.DummyTransport(incoming_data=b"__DECLUSOR_EOF_test_nonce__\n")
        conn, _ = make_shell_connection(trans)

        initial_state: contract.ConnectionState = conn.state
        assert initial_state == contract.ConnectionState.CREATED

        conn.handshake()
        connected_state: contract.ConnectionState = conn.state
        assert connected_state == contract.ConnectionState.CONNECTED

        conn.close()
        closed_state: contract.ConnectionState = conn.state
        assert closed_state == contract.ConnectionState.CLOSED

        # Calling close again must be idempotent
        conn.close()
        reclosed_state: contract.ConnectionState = conn.state
        assert reclosed_state == contract.ConnectionState.CLOSED

    def test_handshake__when_already_connected__raises_connection_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify handshake raises ConnectionError when connection is already connected."""

        conn, trans = make_shell_connection(default_nonce="fixed_handshake_nonce")
        trans.push_incoming(b"__DECLUSOR_EOF_fixed_handshake_nonce__\n")
        conn.handshake()

        with pytest.raises(config.ConnectionError, match="Connection is already initialized"):
            conn.handshake()

    def test_handshake__when_connection_is_closed__raises_connection_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify handshake raises ConnectionError when connection is already closed."""

        conn, _ = make_shell_connection()
        conn.close()

        with pytest.raises(config.ConnectionError, match="Cannot initialize a closed connection"):
            conn.handshake()

    def test_handshake__when_transport_fails__raises_connection_handshake_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify handshake raises ConnectionHandshakeError when reading handshake envelope fails."""

        trans = testing.DummyTransport()
        trans.simulate_error_on_next_read(config.ConnectionTimeoutError("handshake timeout"))
        conn, _ = make_shell_connection(trans)

        with pytest.raises(config.ConnectionHandshakeError, match="Failed waiting for client handshake envelope"):
            conn.handshake()

    def test_handshake__transport_establishment_failure__closes_connection(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Close the connection when a transport layer cannot establish its session."""

        conn, trans = make_shell_connection()
        trans.simulate_error_on_establish(config.ConnectionError("transport negotiation failed"))

        with pytest.raises(config.ConnectionHandshakeError, match="Failed establishing transport session"):
            conn.handshake()

        assert conn.is_closed
        assert trans.is_closed

    def test_handshake__with_ephemeral_envelope__sends_libraries_and_transitions(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify handshake sends libraries and waits for dynamic envelope."""

        conn, trans = make_shell_connection(
            default_nonce="fixed_handshake_nonce",
        )
        trans.push_incoming(b"__DECLUSOR_EOF_fixed_handshake_nonce__\n")
        conn.handshake()

        assert conn.state == contract.ConnectionState.CONNECTED
        assert trans.written_bytes.startswith(b"fixed_handshake_nonce\x00")

    def test_handshake__with_segmented_envelope__accumulates_chunks_properly(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify handshake envelope handles segmented byte streaming properly."""

        trans = testing.DummyTransport(
            incoming_chunks=[
                b"__DECLUSOR_EOF_",
                b"test_",
                b"nonce__\n",
            ]
        )
        conn, _ = make_shell_connection(trans)
        conn.handshake()

        assert conn.state == contract.ConnectionState.CONNECTED

    def test_init__with_invalid_buffer_size__raises_value_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify ShellSocketConnection raises ValueError when buffer_size <= 0."""

        with pytest.raises(ValueError, match="buffer_size must be positive"):
            make_shell_connection(buffer_size=0)

        with pytest.raises(ValueError, match="buffer_size must be positive"):
            make_shell_connection(buffer_size=-1)

    def test_init__non_integer_or_bool_buffer_size__raises_type_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Reject boolean and non-integer buffer_size values fail-fast with TypeError."""

        with pytest.raises(TypeError, match="buffer_size must be an integer"):
            make_shell_connection(buffer_size=True)

        with pytest.raises(TypeError, match="buffer_size must be an integer"):
            make_shell_connection(buffer_size=128.5)  # type: ignore[arg-type]

    def test_write__null_byte_in_payload__raises_value_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Reject embedded null bytes before corrupting the NUL-delimited wire stream."""

        conn, _ = make_shell_connection(connected=True)

        with pytest.raises(ValueError, match="null bytes"):
            conn.write(b"echo bad\x00cmd")

    def test_properties__renderer_and_timeout__delegate_correctly(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify renderer and timeout property accessors."""

        conn, trans = make_shell_connection(timeout=2.5)
        assert conn.renderer is not None
        assert conn.timeout == 2.5
        assert trans.timeout == 2.5

        conn.timeout = 5.0
        assert conn.timeout == 5.0
        assert trans.timeout == 5.0

    def test_write__with_nonce_factory__generates_sequential_nonces(
        self,
        tmp_path: Path,
    ) -> None:
        """Verify ShellSocketConnection utilizes nonce_factory when fixed_nonce is None."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(exist_ok=True)
        launcher = launchers / "shell_socket_client.sh"
        launcher.write_text("$HOST:$PORT", encoding="utf-8")
        (tmp_path / "libraries").mkdir(exist_ok=True)
        (tmp_path / "modules").mkdir(exist_ok=True)

        trans = testing.DummyTransport(peer_address="127.0.0.1:9000")
        renderer = shell_socket.ShellSocketRenderer()
        fs = contract.ImplantFilesystem.from_root(tmp_path)
        files = shell_socket.ShellSocketProcessor(fs)

        counter = 0

        def mock_nonce() -> str:
            nonlocal counter
            counter += 1
            return f"generated_nonce_{counter}"

        conn = shell_socket.ShellSocketConnection(
            trans,
            renderer,
            files,
            fixed_nonce=None,
            nonce_factory=mock_nonce,
        )
        conn._state = contract.ConnectionState.CONNECTED

        conn.write(b"data1")
        assert trans.written_bytes == b"generated_nonce_1\x00data1\x00"
        assert conn.current_nonce == "generated_nonce_1"

        conn.write(b"data2")
        assert trans.written_bytes == b"generated_nonce_1\x00data1\x00generated_nonce_2\x00data2\x00"
        # Current nonce remains pinned to the head of the FIFO queue until read().
        assert conn.current_nonce == "generated_nonce_1"


class TestShellSocketConnectionIO:
    """Tests for ShellSocketConnection command transmission and response reading."""

    def test_write__uses_ephemeral_envelope_framing(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify write transmits ephemeral nonce prefix followed by null-delimited payload."""

        connection, trans = make_shell_connection(default_nonce="fixed_nonce", connected=True)

        connection.write(b"command")
        assert trans.written_bytes == b"fixed_nonce\x00command\x00"

    def test_write__when_connection_is_created__raises_connection_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify write on CREATED connection raises ConnectionError before handshake."""

        conn, _ = make_shell_connection(connected=False)

        with pytest.raises(config.ConnectionError, match="Cannot perform I/O on connection that is not connected"):
            conn.write(b"command")

    def test_write__when_connection_is_closed__raises_connection_closed(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify write on closed connection raises ConnectionClosed."""

        conn, _ = make_shell_connection()
        conn.close()

        with pytest.raises(config.ConnectionClosed, match="Connection is closed"):
            conn.write(b"command")

    def test_write__when_transport_fails__translates_to_connection_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify write translates transport errors into domain ConnectionError."""

        trans = testing.DummyTransport()
        trans.simulate_error_on_next_write(config.ConnectionError("transport write failed"))
        connection, _ = make_shell_connection(trans, connected=True)

        with pytest.raises(config.ConnectionError, match="Failed to write to connection"):
            connection.write(b"command")

        assert len(connection._nonce_queue) == 0
        assert not connection._nonce_ready.is_set()

    def test_write__when_transport_closes_on_timeout_or_error__closes_connection(
        self,
        make_shell_connection: ShellConnectionFactory,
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
        timeout_conn, _ = make_shell_connection(timeout_trans, connected=True)

        with pytest.raises(config.ConnectionTimeoutError, match="write timed out"):
            timeout_conn.write(b"cmd")

        assert timeout_conn.is_closed is True

        error_trans = _ClosingWriteTransport(config.ConnectionError("cipher write error"))
        error_conn, _ = make_shell_connection(error_trans, connected=True)

        with pytest.raises(config.ConnectionError, match="cipher write error"):
            error_conn.write(b"cmd")

        assert error_conn.is_closed is True

    def test_read__when_connection_is_created__raises_connection_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read on CREATED connection raises ConnectionError before handshake."""

        conn, _ = make_shell_connection(connected=False)

        with pytest.raises(config.ConnectionError, match="Cannot perform I/O on connection that is not connected"):
            list(conn.read())

    def test_read__when_connection_is_closed__raises_connection_closed(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read on closed connection raises ConnectionClosed."""

        conn, _ = make_shell_connection()
        conn.close()

        with pytest.raises(config.ConnectionClosed, match="Connection is closed"):
            list(conn.read())

    def test_read__when_nonce_is_missing__returns_empty_cleanly(
        self,
        tmp_path: Path,
    ) -> None:
        """Verify read returns empty generator cleanly when no active command nonce exists."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(exist_ok=True)
        (launchers / "shell_socket_client.sh").write_text("$HOST:$PORT", encoding="utf-8")
        (tmp_path / "libraries").mkdir(exist_ok=True)
        (tmp_path / "modules").mkdir(exist_ok=True)

        trans = testing.DummyTransport(peer_address="127.0.0.1:9000")
        renderer = shell_socket.ShellSocketRenderer()
        fs = contract.ImplantFilesystem.from_root(tmp_path)
        files = shell_socket.ShellSocketProcessor(fs)

        conn = shell_socket.ShellSocketConnection(
            trans,
            renderer,
            files,
            fixed_nonce=None,
        )
        conn._state = contract.ConnectionState.CONNECTED

        assert list(conn.read()) == []

    def test_read__with_ephemeral_envelope__terminates_at_delimiter(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify write transmits ephemeral nonce prefix and read terminates at dynamic envelope."""

        conn, trans = make_shell_connection(default_nonce=None, connected=True)
        conn.write(b"ls -la", nonce="abcdef0123456789")

        assert trans.written_bytes == b"abcdef0123456789\x00ls -la\x00"
        assert conn.current_nonce == "abcdef0123456789"

        envelope = b"__DECLUSOR_EOF_abcdef0123456789__\n"
        trans.push_incoming(b"output_chunk_1\n" + b"output_chunk_2\n" + envelope)

        chunks = list(conn.read())
        assert chunks == [b"output_chunk_1\noutput_chunk_2\n"]

    def test_read__when_delimiter_is_split_across_chunks__yields_payload_cleanly(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read yields command output and terminates when envelope delimiter is split across reads."""

        conn, trans = make_shell_connection(connected=True)
        conn.write(b"id", nonce="split_test_nonce")

        delim = b"__DECLUSOR_EOF_split_test_nonce__\n"
        # Split delimiter across two chunks: chunk 1 has part of payload + first part of delim, chunk 2 has rest of delim
        split_idx = len(delim) // 2
        chunk1 = b"uid=0(root) gid=0(root)\n" + delim[:split_idx]
        chunk2 = delim[split_idx:]
        trans.push_incoming(chunk1)
        trans.push_incoming(chunk2)

        chunks = list(conn.read())
        assert b"".join(chunks) == b"uid=0(root) gid=0(root)\n"

    def test_read__delimiter_split_before_newline__strips_leading_newline_from_next_command(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Ensure a TCP split immediately after the EOF delimiter does not leak '\\n' into the next read."""

        conn, trans = make_shell_connection(connected=True)
        conn.write(b"cmd1", nonce="n1")
        trans.push_incoming(b"out1\n__DECLUSOR_EOF_n1__")
        assert b"".join(conn.read()) == b"out1\n"

        conn.write(b"cmd2", nonce="n2")
        trans.push_incoming(b"\nout2\n__DECLUSOR_EOF_n2__\n")
        assert b"".join(conn.read()) == b"out2\n"

    def test_read__when_write_occurs_while_waiting__unblocks_and_yields_output(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read unblocks and consumes output when write occurs on another thread while waiting."""

        conn, trans = make_shell_connection(connected=True)

        def delayed_write() -> None:
            time.sleep(0.02)
            trans.push_incoming(b"async_output\n__DECLUSOR_EOF_delayed_nonce__\n")
            conn.write(b"delayed_cmd", nonce="delayed_nonce")

        writer_thread = threading.Thread(target=delayed_write, daemon=True)
        writer_thread.start()

        chunks = list(conn.read())
        writer_thread.join(timeout=2.0)

        assert not writer_thread.is_alive()
        assert chunks == [b"async_output\n"]

    def test_read__when_closed_while_waiting__raises_connection_closed(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read unblocks immediately and raises ConnectionClosed when connection is closed while waiting."""

        conn, _ = make_shell_connection(connected=True)

        def delayed_close() -> None:
            time.sleep(0.02)
            conn.close()

        closer_thread = threading.Thread(target=delayed_close, daemon=True)
        closer_thread.start()

        with pytest.raises(config.ConnectionClosed, match="Connection is closed"):
            list(conn.read())

        closer_thread.join(timeout=2.0)
        assert not closer_thread.is_alive()

    def test_read__when_multiple_commands_pipelined__processes_sequential_envelopes(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify sequential pipelined writes and reads process each transaction envelope in order."""

        conn, trans = make_shell_connection(connected=True)

        conn.write(b"cmd1", nonce="nonce1")
        conn.write(b"cmd2", nonce="nonce2")

        trans.push_incoming(b"output1\n__DECLUSOR_EOF_nonce1__\noutput2\n__DECLUSOR_EOF_nonce2__\n")

        chunks1 = list(conn.read())
        assert chunks1 == [b"output1\n"]
        assert conn.current_nonce == "nonce2"

        chunks2 = list(conn.read())
        assert chunks2 == [b"output2\n"]
        assert conn.current_nonce is None

    def test_read__when_transport_times_out__raises_connection_timeout_error(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read raises ConnectionTimeoutError when transport read times out."""

        trans = testing.DummyTransport()
        conn, _ = make_shell_connection(trans, connected=True)
        conn.write(b"cmd", nonce="timeout_nonce")

        trans.simulate_error_on_next_read(config.ConnectionTimeoutError("socket timeout"))

        with pytest.raises(config.ConnectionTimeoutError, match="socket timeout"):
            list(conn.read())

    def test_read__timeout_after_partial_output__preserves_nonce_and_buffer_for_retry(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Timeout mid-response restores the active nonce so retrying read() completes without desync."""

        class _TimeoutOnSecondRead(testing.DummyTransport):
            def __init__(self) -> None:
                super().__init__()
                self._reads = 0

            def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
                self._reads += 1
                if self._reads == 2:
                    raise config.ConnectionTimeoutError("partial timeout")
                return super().read(max_bytes)

        trans = _TimeoutOnSecondRead()
        conn, _ = make_shell_connection(trans, connected=True)
        conn.write(b"cmd", nonce="retry_nonce")
        trans.push_incoming(b"part1_")

        gen = conn.read()
        with pytest.raises(config.ConnectionTimeoutError, match="partial timeout"):
            list(gen)

        assert not conn.is_closed
        assert conn.current_nonce == "retry_nonce"

        trans.push_incoming(b"part2__DECLUSOR_EOF_retry_nonce__\n")
        assert b"".join(conn.read()) == b"part1_part2"
        assert conn.current_nonce is None

    def test_read__when_client_closes_stream_unexpectedly__raises_connection_closed(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read raises ConnectionClosed when remote peer closes during stream."""

        trans = testing.DummyTransport()
        conn, _ = make_shell_connection(trans, connected=True)
        conn.write(b"cmd", nonce="closed_nonce")

        with pytest.raises(config.ConnectionClosed, match="Connection closed by client during response stream"):
            list(conn.read())

    def test_read__when_transport_error_during_read__translates_to_connection_closed(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Verify read translates generic transport errors to ConnectionClosed."""

        trans = testing.DummyTransport()
        conn, _ = make_shell_connection(trans, connected=True)
        conn.write(b"cmd", nonce="error_nonce")

        trans.simulate_error_on_next_read(config.ConnectionError("network reset"))

        with pytest.raises(config.ConnectionClosed, match="Connection interrupted during read"):
            list(conn.read())

    def test_handshake__oversized_response_without_delimiter__closes_and_raises(
        self,
        make_shell_connection: ShellConnectionFactory,
    ) -> None:
        """Handshake aborts with ConnectionHandshakeError and closes when response exceeds 64 KiB."""

        trans = testing.DummyTransport()
        conn, _ = make_shell_connection(trans, default_nonce="hs_nonce", connected=False)
        trans.push_incoming(b"A" * 70000)

        with pytest.raises(config.ConnectionHandshakeError, match="maximum allowed size"):
            conn.handshake()

        assert conn.is_closed
