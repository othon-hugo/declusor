"""Unit and loopback interop tests for XorTransportExtension and its Python connector."""

import threading
from collections.abc import Callable
from typing import cast

import pytest
from declusor import config, transport

from declusor_transport_xor import XorTransport, XorTransportExtension


class TestXorTransportExtension:
    """Verify XOR transport CLI options, runtime wrapping, and client connector interop."""

    def test_validate__empty_transport_key__raises_parser_error(self) -> None:
        """Reject empty transport_key during validation."""

        options = XorTransportExtension.extract_options({"transport_key": ""})
        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, options)

        with pytest.raises(config.ParserError, match="cannot be empty"):
            XorTransportExtension.validate(cfg)

    def test_python_connector__loopback_roundtrip__interoperates_with_server_xor_transport(self) -> None:
        """Verify generated Python _XorChannel interoperates with server XorTransport over loopback."""

        listener = transport.TcpListener("127.0.0.1", 0)
        options = XorTransportExtension.extract_options({"transport_key": "custom-xor-secret"})
        cfg = XorTransportExtension.build_config("127.0.0.1", listener.port, options)
        runtime = XorTransportExtension.build_runtime(cfg)
        connector_source = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector_source

        ns: dict[str, object] = {}
        exec(compile(connector_source, "<xor-connector>", "exec"), ns)
        connect_fn = cast(Callable[[], object], ns["_connect"])

        client_received = bytearray()
        errors: list[BaseException] = []

        def run_client() -> None:
            chan: object | None = None
            try:
                chan = connect_fn()
                chan.write(b"hello-xor-1")  # type: ignore[attr-defined]
                chan.write(b"hello-xor-2")  # type: ignore[attr-defined]
                reply = chan.read_exact(9)  # type: ignore[attr-defined]
                if reply is not None:
                    client_received.extend(reply)
            except BaseException as exc:
                errors.append(exc)
            finally:
                if chan is not None:
                    chan.close()  # type: ignore[attr-defined]

        thread = threading.Thread(target=run_client, daemon=True)
        thread.start()

        try:
            accepted = listener.accept(timeout=5.0)
            active = runtime.wrap_transport(accepted)
            assert isinstance(active, XorTransport)
            try:
                active.establish()
                assert active.read_exact(11) == b"hello-xor-1"
                assert active.read_exact(11) == b"hello-xor-2"
                active.write(b"reply-xor")
            finally:
                active.close()
        finally:
            listener.close()
            thread.join(timeout=5.0)

        assert not errors
        assert bytes(client_received) == b"reply-xor"
