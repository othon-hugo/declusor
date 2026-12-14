"""Core integration tests for loopback TCP transport primitives and ITransportLayer decorators."""

import socket
import threading

from declusor import config, contract, transport, util


class _InvertLayer(contract.ITransportLayer):
    """Minimal deterministic byte-stream decorator for loopback primitive integration tests."""

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        chunk = self._transport.read(max_bytes)
        return util.xor_bytes(chunk, b"\xff") if chunk else b""

    def write(self, data: bytes, /) -> None:
        if data:
            self._transport.write(util.xor_bytes(data, b"\xff"))


class TestLoopbackTransportStack:
    """Integration tests exercising TcpListener + SocketTransport + ITransportLayer over loopback."""

    def test_loopback_roundtrip__plain_socket_transport__preserves_bidirectional_payload(
        self,
        loopback_tcp_listener: transport.TcpListener,
    ) -> None:
        """Verify TcpListener and SocketTransport roundtrip bidirectional data over loopback."""

        client_errors: list[BaseException] = []
        client_received = bytearray()

        def run_client() -> None:
            client_sock: socket.socket | None = None
            client_tx: transport.SocketTransport | None = None
            try:
                client_sock = socket.create_connection(("127.0.0.1", loopback_tcp_listener.port), timeout=5.0)
                client_tx = transport.SocketTransport(client_sock, timeout=5.0)
                client_tx.establish()
                client_tx.write(b"ping-from-client")
                client_received.extend(client_tx.read(1024))
                client_tx.close()
            except BaseException as exc:
                client_errors.append(exc)
            finally:
                if client_tx is not None:
                    client_tx.close()
                elif client_sock is not None:
                    client_sock.close()

        thread = threading.Thread(target=run_client, daemon=True)
        thread.start()

        server_tx = loopback_tcp_listener.accept(timeout=5.0)
        try:
            server_tx.establish()
            received_from_client = server_tx.read(1024)
            server_tx.write(b"pong-from-server")
        finally:
            server_tx.close()
            thread.join(timeout=5.0)

        assert not client_errors, f"Client thread failed: {client_errors!r}"
        assert received_from_client == b"ping-from-client"
        assert bytes(client_received) == b"pong-from-server"
        assert server_tx.is_closed

    def test_loopback_roundtrip__transport_layer_decorator__preserves_bidirectional_payload(
        self,
        loopback_tcp_listener: transport.TcpListener,
    ) -> None:
        """Verify ITransportLayer decorators compose cleanly over SocketTransport on loopback."""

        client_errors: list[BaseException] = []
        client_received = bytearray()

        def run_client() -> None:
            client_sock: socket.socket | None = None
            client_layer: _InvertLayer | None = None
            try:
                client_sock = socket.create_connection(("127.0.0.1", loopback_tcp_listener.port), timeout=5.0)
                client_layer = _InvertLayer(transport.SocketTransport(client_sock, timeout=5.0))
                client_layer.establish()
                client_layer.write(b"layered-ping")
                client_received.extend(client_layer.read(1024))
                client_layer.close()
            except BaseException as exc:
                client_errors.append(exc)
            finally:
                if client_layer is not None:
                    client_layer.close()
                elif client_sock is not None:
                    client_sock.close()

        thread = threading.Thread(target=run_client, daemon=True)
        thread.start()

        server_layer = _InvertLayer(loopback_tcp_listener.accept(timeout=5.0))
        try:
            server_layer.establish()
            received_from_client = server_layer.read(1024)
            server_layer.write(b"layered-pong")
        finally:
            server_layer.close()
            thread.join(timeout=5.0)

        assert not client_errors, f"Client thread failed: {client_errors!r}"
        assert received_from_client == b"layered-ping"
        assert bytes(client_received) == b"layered-pong"
        assert server_layer.is_closed
