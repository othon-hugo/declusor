"""Unit and loopback tests for TcpTransportExtension and its client connectors."""

import threading
from collections.abc import Callable
from typing import cast

import pytest
from declusor import config, transport

from declusor_transport_tcp import TcpTransportExtension


class TestTcpTransportExtension:
    """Verify plain TCP transport runtime, listener creation, and client connectors."""

    def test_render_client_connector__python_and_posix__produces_expected_connectors(self) -> None:
        """Render Python and POSIX connectors and reject unsupported runtimes."""

        cfg = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}))
        runtime = TcpTransportExtension.build_runtime(cfg)

        py_connector = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)
        assert "def _connect(sock=None):" in py_connector
        assert "127.0.0.1" in py_connector
        assert "4444" in py_connector
        assert "'" not in py_connector

        sh_connector = runtime.render_client_connector(config.TargetRuntime.POSIX_SH.value)
        assert sh_connector == 'exec 3<>"/dev/tcp/127.0.0.1/4444" || exit 1'

        with pytest.raises(config.TransportError):
            runtime.render_client_connector("unsupported_runtime")

    def test_python_connector__loopback_roundtrip__exchanges_bytes_with_tcp_listener(self) -> None:
        """Verify generated Python TCP connector interoperates with TcpTransportRuntime listener."""

        listener = transport.TcpListener("127.0.0.1", 0)
        cfg = TcpTransportExtension.build_config("127.0.0.1", listener.port, TcpTransportExtension.extract_options({}))
        runtime = TcpTransportExtension.build_runtime(cfg)
        connector_source = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)

        ns: dict[str, object] = {}
        exec(compile(connector_source, "<tcp-connector>", "exec"), ns)
        connect_fn = cast(Callable[[], object], ns["_connect"])

        client_received = bytearray()
        errors: list[BaseException] = []

        def run_client() -> None:
            chan: object | None = None
            try:
                chan = connect_fn()
                chan.write(b"hello-tcp")  # type: ignore[attr-defined]
                reply = chan.read_exact(8)  # type: ignore[attr-defined]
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
            try:
                active.establish()
                assert active.read_exact(9) == b"hello-tcp"
                active.write(b"pong-tcp")
            finally:
                active.close()
        finally:
            listener.close()
            thread.join(timeout=5.0)

        assert not errors
        assert bytes(client_received) == b"pong-tcp"
