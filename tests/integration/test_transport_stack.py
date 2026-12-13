"""Core integration tests for loopback TCP transport stacks (TCP, XOR, HMAC)."""

import socket
import threading

import pytest

from declusor import config, transport


class TestLoopbackTransportStack:
    """Integration tests exercising TcpListener + SocketTransport + wrap_transport over loopback."""

    @pytest.mark.parametrize(
        ("layer", "custom_key"),
        [
            (config.TransportLayer.TCP, None),
            (config.TransportLayer.XOR, None),
            (config.TransportLayer.XOR, b"custom-xor-loopback-key"),
            (config.TransportLayer.HMAC, None),
            (config.TransportLayer.HMAC, b"custom-hmac-loopback-key"),
        ],
    )
    def test_loopback_roundtrip__all_transport_layers__preserves_bidirectional_payload(
        self,
        loopback_tcp_listener: transport.TcpListener,
        layer: config.TransportLayer,
        custom_key: bytes | None,
    ) -> None:
        """Verify TCP, XOR, and HMAC layers roundtrip bidirectional data over real loopback sockets."""

        client_errors: list[BaseException] = []
        client_received = bytearray()

        def run_client() -> None:
            client_sock: socket.socket | None = None
            client_tx: transport.SocketTransport | None = None
            try:
                client_sock = socket.create_connection(("127.0.0.1", loopback_tcp_listener.port), timeout=5.0)
                client_tx = transport.SocketTransport(client_sock, timeout=5.0)
                wrapped_client = transport.wrap_transport(
                    client_tx,
                    layer,
                    key=custom_key,
                    hmac_role="initiator",
                )
                wrapped_client.establish()
                wrapped_client.write(b"ping-from-client")
                client_received.extend(wrapped_client.read(1024))
                wrapped_client.close()
            except BaseException as exc:
                client_errors.append(exc)
            finally:
                if client_tx is not None:
                    client_tx.close()
                elif client_sock is not None:
                    client_sock.close()

        thread = threading.Thread(target=run_client, daemon=True)
        thread.start()

        server_base = loopback_tcp_listener.accept(timeout=5.0)
        server_wrapped = transport.wrap_transport(
            server_base,
            layer,
            key=custom_key,
            hmac_role="responder",
        )
        try:
            server_wrapped.establish()
            received_from_client = server_wrapped.read(1024)
            server_wrapped.write(b"pong-from-server")
        finally:
            server_wrapped.close()
            thread.join(timeout=5.0)

        assert not client_errors, f"Client thread failed: {client_errors!r}"
        assert received_from_client == b"ping-from-client"
        assert bytes(client_received) == b"pong-from-server"
        assert server_wrapped.is_closed
