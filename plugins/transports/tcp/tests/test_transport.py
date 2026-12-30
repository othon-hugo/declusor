"""Unit and loopback tests for TcpTransportExtension and its client connectors."""

import subprocess
from typing import Protocol, cast

import pytest
from declusor import config, testing, transport

from declusor_transport_tcp import TcpTransportExtension


class _TcpClientChannel(Protocol):
    def read_exact(self, n: int) -> bytes | None: ...
    def write(self, d: bytes) -> None: ...
    def close(self) -> None: ...


class _TcpConnectFn(Protocol):
    def __call__(self, sock: object = None) -> _TcpClientChannel: ...


class TestTcpTransportExtension:
    """Verify plain TCP transport runtime, validation, and client connectors."""

    def test_render_client_connector__python_and_posix__produces_expected_connectors(self) -> None:
        """Render Python and Bash connectors and reject unsupported runtimes."""

        cfg = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}))
        runtime = TcpTransportExtension.build_runtime(cfg)

        py_connector = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)
        assert "def _connect(sock=None):" in py_connector
        assert "127.0.0.1" in py_connector
        assert "4444" in py_connector
        assert "'" not in py_connector

        sh_connector = runtime.render_client_connector(config.TargetRuntime.BASH.value)
        assert sh_connector == 'if ! { true >&3; } 2>/dev/null; then exec 3<>"/dev/tcp/127.0.0.1/4444" || exit 1; fi'

        with pytest.raises(config.TransportError):
            runtime.render_client_connector("unsupported_runtime")

    def test_bash_connector__stageless_execution__connects_fd3_and_transfers_bytes(self) -> None:
        """Bash connector opens FD 3 to the listener when FD 3 is not already open."""

        listener = transport.TcpListener("127.0.0.1", 0)

        try:
            cfg = TcpTransportExtension.build_config("127.0.0.1", listener.local_port, TcpTransportExtension.extract_options({}))
            sh_connector = TcpTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.BASH.value)
            script = f'{sh_connector}\nprintf "hello_bash" >&3\nIFS= read -r -n 5 -u 3 reply\nprintf "%s" "$reply"'
            proc = subprocess.Popen(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)

            try:
                accepted = listener.accept(timeout=5.0)
                try:
                    assert accepted.read_exact(10) == b"hello_bash"
                    accepted.write(b"world")
                finally:
                    accepted.close()

                stdout, stderr = proc.communicate(timeout=5.0)
                assert proc.returncode == 0, f"bash failed: {stderr!r}"
                assert stdout == b"world"
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5.0)
        finally:
            listener.close()

    def test_bash_connector__staged_preopened_fd3__reuses_existing_fd3_without_reconnecting(self) -> None:
        """Bash connector honors a pre-opened FD 3 without dialing the fallback endpoint."""

        live_listener = transport.TcpListener("127.0.0.1", 0)
        dead_listener = transport.TcpListener("127.0.0.1", 0)
        dead_port = dead_listener.local_port
        dead_listener.close()

        try:
            cfg = TcpTransportExtension.build_config("127.0.0.1", dead_port, TcpTransportExtension.extract_options({}))
            sh_connector = TcpTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.BASH.value)
            script = f'exec 3<>"/dev/tcp/127.0.0.1/{live_listener.local_port}" || exit 2\n{sh_connector}\nprintf "reused_fd3" >&3'
            proc = subprocess.Popen(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)

            try:
                accepted = live_listener.accept(timeout=5.0)
                try:
                    assert accepted.read_exact(10) == b"reused_fd3"
                finally:
                    accepted.close()

                _, stderr = proc.communicate(timeout=5.0)
                assert proc.returncode == 0, f"bash failed: {stderr!r}"
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5.0)
        finally:
            live_listener.close()

    def test_bash_connector__closed_port_without_fd3__exits_nonzero(self) -> None:
        """Bash connector exits with status 1 when FD 3 is absent and the port is closed."""

        dead_listener = transport.TcpListener("127.0.0.1", 0)
        dead_port = dead_listener.local_port
        dead_listener.close()

        cfg = TcpTransportExtension.build_config("127.0.0.1", dead_port, TcpTransportExtension.extract_options({}))
        sh_connector = TcpTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.BASH.value)
        result = subprocess.run(
            ["bash", "-c", f"{sh_connector}\necho unreachable"],
            capture_output=True,
            close_fds=True,
            timeout=5.0,
            check=False,
        )

        assert result.returncode == 1
        assert result.stdout == b""

    def test_python_connector__recv_chunk_cap_truncated_eof_and_timeout_propagation(self) -> None:
        """Python TCP connector caps recv chunks at 4096, fails closed on truncation, and propagates timeout."""

        cfg = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}), timeout=3.5)
        connector = TcpTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector
        assert "_TO = 3.5" in connector

        namespace: dict[str, object] = {}
        exec(compile(connector, "<tcp-connector>", "exec"), namespace)
        recorded_timeouts: list[float | None] = []
        created_sock = testing.DummySocket(incoming_bytes=b"A" * 10_000)

        class _FakeSocketModule:
            @staticmethod
            def create_connection(_addr: tuple[str, int], *, timeout: float | None = None) -> testing.DummySocket:
                recorded_timeouts.append(timeout)
                return created_sock

        namespace["socket"] = _FakeSocketModule
        connect_fn = cast(_TcpConnectFn, namespace["_connect"])

        chan = connect_fn()
        assert recorded_timeouts == [3.5]
        assert chan.read_exact(10_000) == b"A" * 10_000
        assert max(created_sock.recv_calls) == 4096
        chan.close()

        # Pre-opened socket receives configured timeout on upgrade.
        upgraded_sock = testing.DummySocket(incoming_bytes=b"")
        upgraded_chan = connect_fn(upgraded_sock)
        assert upgraded_sock.timeout == 3.5
        assert upgraded_chan.read_exact(5) is None
        upgraded_chan.close()

        # Truncated stream mid-read closes socket and raises EOFError.
        truncated_sock = testing.DummySocket(incoming_bytes=b"abc")
        truncated_chan = connect_fn(truncated_sock)
        with pytest.raises(EOFError):
            truncated_chan.read_exact(5)
        assert truncated_sock.closed is True

    def test_build_config__shell_injection_host__raises_value_error(self) -> None:
        """Fail fast when constructing TransportConfig with shell or Python injection metacharacters."""

        with pytest.raises(ValueError, match="forbidden characters"):
            TcpTransportExtension.build_config('127.0.0.1";id;#', 4444, TcpTransportExtension.extract_options({}))

    def test_python_connector__stageless_and_staged_roundtrip__succeeds(self) -> None:
        """Verify both _connect() and _connect(sock) interoperate with TcpTransportRuntime."""

        testing.assert_python_connector_roundtrip(TcpTransportExtension)

    def test_wrap_transport__timeout_propagation__applies_only_when_configured(self) -> None:
        """wrap_transport applies TransportConfig.timeout when set and preserves existing timeout when None."""

        cfg_with_timeout = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}), timeout=4.5)
        base_with = testing.DummyTransport()
        base_with.timeout = 1.0
        TcpTransportExtension.build_runtime(cfg_with_timeout).wrap_transport(base_with)
        assert base_with.timeout == 4.5

        cfg_without_timeout = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}), timeout=None)
        base_without = testing.DummyTransport()
        base_without.timeout = 2.0
        TcpTransportExtension.build_runtime(cfg_without_timeout).wrap_transport(base_without)
        assert base_without.timeout == 2.0
