"""Unit and loopback interop tests for XorTransportExtension and its Python connector."""

import pytest
from declusor import config, testing

from declusor_transport_xor import XorTransportExtension


class TestXorTransportExtension:
    """Verify XOR transport CLI options, runtime wrapping, and client connector interop."""

    def test_validate__empty_transport_key__raises_parser_error(self) -> None:
        """Reject empty transport_key during validation."""

        options = XorTransportExtension.extract_options({"transport_key": ""})
        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, options)

        with pytest.raises(config.ParserError, match="cannot be empty"):
            XorTransportExtension.validate(cfg)

    def test_build_config__shell_injection_host__raises_value_error(self) -> None:
        """Fail fast when constructing TransportConfig with host injection metacharacters."""

        with pytest.raises(ValueError, match="forbidden characters"):
            XorTransportExtension.build_config("127.0.0.1$(id)", 4444, XorTransportExtension.extract_options({}))

    def test_supports_socket_upgrade__is_disabled(self) -> None:
        """XOR transport rejects STAGED raw socket upgrade before wire wrapping."""

        assert XorTransportExtension.supports_socket_upgrade is False
        assert XorTransportExtension.capabilities().supports_socket_upgrade is False

    def test_python_connector__single_quote_free_and_roundtrip__succeeds(self) -> None:
        """Verify generated Python connector avoids single quotes and passes stageless round-trips including >64 KiB."""

        options = {"transport_key": "custom-xor-secret"}
        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options(options))
        connector = XorTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector
        large_a = bytes(i % 256 for i in range(130_000))
        large_b = bytes((i * 3) % 256 for i in range(130_000))
        testing.assert_python_connector_roundtrip(
            XorTransportExtension,
            options=options,
            payloads=((b"ping", b"pong"), (large_a, large_b)),
        )

    def test_python_connector__socket_upgrade_passed__closes_socket_and_raises_value_error(self) -> None:
        """Calling XOR _connect(sock) with a non-None socket closes it and raises ValueError."""

        from collections.abc import Callable
        from typing import cast

        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({"transport_key": "secret"}))
        connector = XorTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)
        namespace: dict[str, object] = {}
        exec(compile(connector, "<xor-connector>", "exec"), namespace)
        connect_fn = cast(Callable[[object], object], namespace["_connect"])
        dummy_sock = testing.DummySocket()

        with pytest.raises(ValueError, match="does not support socket upgrade"):
            connect_fn(dummy_sock)

        assert dummy_sock.closed is True

    def test_python_connector__recv_cap_truncated_read_write_failure_and_timeout(self) -> None:
        """Verify XOR connector caps recv at 4096, fails closed on read/write errors, and passes timeout."""

        from collections.abc import Callable
        from typing import Protocol, cast

        class _XorClientChannel(Protocol):
            def read_exact(self, n: int) -> bytes | None: ...
            def write(self, d: bytes) -> None: ...
            def close(self) -> None: ...

        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({"transport_key": "secret"}), timeout=4.5)
        connector = XorTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)
        assert "_TO = 4.5" in connector

        namespace: dict[str, object] = {}
        exec(compile(connector, "<xor-connector>", "exec"), namespace)
        recorded_timeouts: list[float | None] = []
        active_sock = testing.DummySocket(incoming_bytes=b"\x00" * 10_000)

        class _FakeSocketModule:
            @staticmethod
            def create_connection(_addr: tuple[str, int], *, timeout: float | None = None) -> testing.DummySocket:
                recorded_timeouts.append(timeout)
                return active_sock

        namespace["socket"] = _FakeSocketModule
        connect_fn = cast(Callable[[], _XorClientChannel], namespace["_connect"])

        chan = connect_fn()
        assert recorded_timeouts == [4.5]
        data = chan.read_exact(10_000)
        assert data is not None and len(data) == 10_000
        assert max(active_sock.recv_calls) == 4096

        # Truncated read closes socket fail-closed.
        active_sock.feed(b"abc")
        with pytest.raises(EOFError):
            chan.read_exact(5)
        assert active_sock.closed is True

        # Write error closes socket and rejects subsequent writes.
        active_sock = testing.DummySocket()
        active_sock.sendall_error = OSError("broken pipe")
        chan2 = connect_fn()
        with pytest.raises(OSError, match="broken pipe"):
            chan2.write(b"payload")
        assert active_sock.closed is True
        with pytest.raises(ValueError, match="closed"):
            chan2.write(b"more")

    def test_wrap_transport__timeout_propagation__applies_only_when_configured(self) -> None:
        """wrap_transport applies TransportConfig.timeout when set and preserves existing timeout when None."""

        cfg_with_timeout = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({}), timeout=4.5)
        base_with = testing.DummyTransport()
        base_with.timeout = 1.0
        XorTransportExtension.build_runtime(cfg_with_timeout).wrap_transport(base_with)
        assert base_with.timeout == 4.5

        cfg_without_timeout = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({}), timeout=None)
        base_without = testing.DummyTransport()
        base_without.timeout = 2.0
        XorTransportExtension.build_runtime(cfg_without_timeout).wrap_transport(base_without)
        assert base_without.timeout == 2.0

    def test_python_connector__init_failure_closes_created_socket(self) -> None:
        """XOR Python connector closes the created socket if _XorChannel initialization raises."""

        from collections.abc import Callable
        from typing import cast

        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({"transport_key": "secret"}))
        connector = XorTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        dummy_sock = testing.DummySocket()
        namespace: dict[str, object] = {}
        exec(compile(connector, "<xor-connector>", "exec"), namespace)

        class _FakeSocketModule:
            @staticmethod
            def create_connection(_addr: tuple[str, int]) -> testing.DummySocket:
                return dummy_sock

        class _FailingXorChannel:
            def __init__(self, _sock: object, _key: bytes) -> None:
                raise ValueError("bad init")

        namespace["socket"] = _FakeSocketModule
        namespace["_XorChannel"] = _FailingXorChannel
        connect_fn = cast(Callable[[], object], namespace["_connect"])

        with pytest.raises(ValueError, match="bad init"):
            connect_fn()

        assert dummy_sock.closed is True

    def test_configure_parser__transport_key_help__documents_random_session_key_default(self) -> None:
        """Help text for --transport-key documents random 32-byte session key generation."""

        import argparse

        parser = argparse.ArgumentParser(prog="declusor")
        XorTransportExtension.configure_parser(parser)
        help_text = parser.format_help()

        assert "default:" in help_text
        assert "random 32-byte session key" in help_text

    def test_build_runtime__omitted_key__generates_distinct_32_byte_keys(self) -> None:
        """Omitting transport_key generates a fresh random 32-byte session key per runtime."""

        from declusor_transport_xor.transport import XorTransportRuntime

        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({}))
        runtime_a = XorTransportExtension.build_runtime(cfg)
        runtime_b = XorTransportExtension.build_runtime(cfg)

        assert isinstance(runtime_a, XorTransportRuntime)
        assert isinstance(runtime_b, XorTransportRuntime)
        assert len(runtime_a.key) == 32
        assert len(runtime_b.key) == 32
        assert runtime_a.key != runtime_b.key
