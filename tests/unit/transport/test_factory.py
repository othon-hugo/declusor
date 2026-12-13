"""Unit tests for the single-layer wrap_transport factory in declusor.transport.factory."""

import threading

import pytest

from declusor import config, testing, transport


class TestWrapTransport:
    """Tests verifying wrap_transport layer selection and validation."""

    def test_wrap_transport__tcp_layer__returns_base_transport_unchanged(self) -> None:
        """TCP transport layer returns the underlying transport instance without wrapping."""

        base = testing.DummyTransport()

        wrapped = transport.wrap_transport(base, config.TransportLayer.TCP)

        assert wrapped is base

    def test_wrap_transport__xor_layer__wraps_in_xor_transport_and_roundtrips(self) -> None:
        """XOR transport layer wraps the base transport with XorTransport and preserves roundtrip data."""

        server_raw, client_raw = testing.create_memory_transport_pair()

        server = transport.wrap_transport(server_raw, config.TransportLayer.XOR)
        client = transport.wrap_transport(client_raw, config.TransportLayer.XOR)

        assert isinstance(server, transport.XorTransport)
        assert isinstance(client, transport.XorTransport)

        client.write(b"secret payload")

        assert server.read(1024) == b"secret payload"

    def test_wrap_transport__hmac_layer__wraps_in_hmac_transport_and_roundtrips(self) -> None:
        """HMAC transport layer wraps the base transport with HmacTransport and authenticates frames."""

        server_raw, client_raw = testing.create_memory_transport_pair()

        server = transport.wrap_transport(server_raw, config.TransportLayer.HMAC, hmac_role="responder")
        client = transport.wrap_transport(client_raw, config.TransportLayer.HMAC, hmac_role="initiator")

        assert isinstance(server, transport.HmacTransport)
        assert isinstance(client, transport.HmacTransport)

        errors: list[BaseException] = []

        def run_client() -> None:
            try:
                client.establish()
                client.write(b"authenticated message")
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=run_client, daemon=True)
        thread.start()

        server.establish()
        received = server.read(1024)
        thread.join(timeout=5)

        assert not errors
        assert received == b"authenticated message"

    def test_wrap_transport__none_base_transport__raises_type_error(self) -> None:
        """Passing None as base_transport fails fast with TypeError."""

        with pytest.raises(TypeError, match="base_transport"):
            transport.wrap_transport(None, config.TransportLayer.TCP)  # type: ignore[arg-type]

    def test_wrap_transport__unsupported_layer__raises_value_error(self) -> None:
        """Passing an unrecognized transport layer fails fast with ValueError."""

        base = testing.DummyTransport()

        with pytest.raises(ValueError, match="Unsupported transport layer"):
            transport.wrap_transport(base, "invalid")  # type: ignore[arg-type]

    def test_wrap_transport__custom_xor_key__roundtrips_with_matching_key(self) -> None:
        """Custom XOR key is forwarded to XorTransport and decrypts only with matching key."""

        server_raw, client_raw = testing.create_memory_transport_pair()
        custom_key = b"custom-xor-secret"

        server = transport.wrap_transport(server_raw, config.TransportLayer.XOR, key=custom_key)
        client = transport.wrap_transport(client_raw, config.TransportLayer.XOR, key=custom_key)

        client.write(b"custom key payload")

        assert server.read(1024) == b"custom key payload"

    def test_wrap_transport__custom_hmac_key__authenticates_with_matching_key(self) -> None:
        """Custom HMAC key is forwarded to HmacTransport and completes handshake."""

        server_raw, client_raw = testing.create_memory_transport_pair()
        custom_key = b"custom-hmac-secret"

        server = transport.wrap_transport(server_raw, config.TransportLayer.HMAC, key=custom_key, hmac_role="responder")
        client = transport.wrap_transport(client_raw, config.TransportLayer.HMAC, key=custom_key, hmac_role="initiator")

        errors: list[BaseException] = []

        def run_client() -> None:
            try:
                client.establish()
                client.write(b"custom hmac message")
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=run_client, daemon=True)
        thread.start()

        server.establish()
        received = server.read(1024)
        thread.join(timeout=5)

        assert not errors
        assert received == b"custom hmac message"
