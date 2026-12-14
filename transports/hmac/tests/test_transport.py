"""Unit and loopback interop tests for HmacTransportExtension and its Python initiator connector."""

import threading
from collections.abc import Callable
from typing import cast

import pytest
from declusor import config, transport

from declusor_transport_hmac import HmacTransport, HmacTransportExtension


class TestHmacTransportExtension:
    """Verify HMAC transport CLI options, responder wrapping, and initiator connector interop."""

    def test_validate__empty_transport_key__raises_parser_error(self) -> None:
        """Reject empty transport_key during validation."""

        options = HmacTransportExtension.extract_options({"transport_key": ""})
        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, options)

        with pytest.raises(config.ParserError, match="cannot be empty"):
            HmacTransportExtension.validate(cfg)

    def test_python_connector__loopback_mutual_handshake__interoperates_with_server_responder(self) -> None:
        """Verify generated Python initiator _HmacChannel completes handshake with server responder."""

        listener = transport.TcpListener("127.0.0.1", 0)
        options = HmacTransportExtension.extract_options({"transport_key": "custom-hmac-secret"})
        cfg = HmacTransportExtension.build_config("127.0.0.1", listener.port, options)
        runtime = HmacTransportExtension.build_runtime(cfg)
        connector_source = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector_source

        ns: dict[str, object] = {}
        exec(compile(connector_source, "<hmac-connector>", "exec"), ns)
        connect_fn = cast(Callable[[], object], ns["_connect"])

        client_received = bytearray()
        errors: list[BaseException] = []

        def run_client() -> None:
            chan: object | None = None
            try:
                chan = connect_fn()
                chan.write(b"hello-hmac")  # type: ignore[attr-defined]
                reply = chan.read_exact(10)  # type: ignore[attr-defined]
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
            assert isinstance(active, HmacTransport)
            try:
                active.establish()
                assert active.read_exact(10) == b"hello-hmac"
                active.write(b"reply-hmac")
            finally:
                active.close()
        finally:
            listener.close()
            thread.join(timeout=5.0)

        assert not errors
        assert bytes(client_received) == b"reply-hmac"
