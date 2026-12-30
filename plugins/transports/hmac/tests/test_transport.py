"""Unit and loopback interop tests for HmacTransportExtension and its Python initiator connector."""

import pytest
from declusor import config, testing

from declusor_transport_hmac import HmacTransportExtension


class TestHmacTransportExtension:
    """Verify HMAC transport CLI options, responder wrapping, and initiator connector interop."""

    def test_validate__empty_transport_key__raises_parser_error(self) -> None:
        """Reject empty transport_key during validation."""

        options = HmacTransportExtension.extract_options({"transport_key": ""})
        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, options)

        with pytest.raises(config.ParserError, match="cannot be empty"):
            HmacTransportExtension.validate(cfg)

    def test_build_config__shell_injection_host__raises_value_error(self) -> None:
        """Fail fast when constructing TransportConfig with host injection metacharacters."""

        with pytest.raises(ValueError, match="forbidden characters"):
            HmacTransportExtension.build_config("127.0.0.1`id`", 4444, HmacTransportExtension.extract_options({}))

    def test_supports_socket_upgrade__is_disabled(self) -> None:
        """HMAC transport rejects STAGED raw socket upgrade before wire authentication."""

        assert HmacTransportExtension.supports_socket_upgrade is False
        assert HmacTransportExtension.capabilities().supports_socket_upgrade is False

    def test_python_connector__single_quote_free_and_roundtrip__succeeds(self) -> None:
        """Verify generated Python initiator connector avoids single quotes and passes stageless multi-frame round-trips."""

        options = {"transport_key": "custom-hmac-secret"}
        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options(options))
        connector = HmacTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector
        large_a = bytes(i % 256 for i in range(150_000))
        large_b = bytes((i * 7) % 256 for i in range(150_000))
        testing.assert_python_connector_roundtrip(
            HmacTransportExtension,
            options=options,
            payloads=((b"ping", b"pong"), (b"\x00\xffbinary", b"ok\x01\xfe"), (large_a, large_b)),
        )

    def test_python_connector__socket_upgrade_passed__closes_socket_and_raises_value_error(self) -> None:
        """Calling HMAC _connect(sock) with a non-None socket closes it and raises ValueError."""

        from collections.abc import Callable
        from typing import cast

        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({"transport_key": "secret"}))
        connector = HmacTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)
        namespace: dict[str, object] = {}
        exec(compile(connector, "<hmac-connector>", "exec"), namespace)
        connect_fn = cast(Callable[[object], object], namespace["_connect"])
        dummy_sock = testing.DummySocket()

        with pytest.raises(ValueError, match="does not support socket upgrade"):
            connect_fn(dummy_sock)

        assert dummy_sock.closed is True

    def test_python_connector__eof_truncation_buffer_preservation_fail_closed_and_overflow(self) -> None:
        """Verify client _HmacChannel parity for EOF, truncation, _buf preservation, fail-closed errors, overflow, recv cap, and timeout."""

        import hashlib
        import hmac
        import struct
        import threading
        from collections.abc import Callable
        from typing import Protocol, cast

        from declusor_transport_hmac.layer import HmacTransport

        class _HmacClientChannel(Protocol):
            _est: bool
            _buf: bytearray
            _sc: int
            _s: object

            def read_exact(self, n: int) -> bytes | None: ...
            def read(self, max_bytes: int = 4096) -> bytes: ...
            def write(self, d: bytes) -> None: ...
            def close(self) -> None: ...

        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({"transport_key": "secret"}), timeout=4.5)
        connector = HmacTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)
        assert "_TO = 4.5" in connector

        namespace: dict[str, object] = {}
        exec(compile(connector, "<hmac-connector>", "exec"), namespace)
        recorded_timeouts: list[float | None] = []
        created_sock = testing.DummySocket()

        class _FakeSocketModule:
            @staticmethod
            def create_connection(_addr: tuple[str, int], *, timeout: float | None = None) -> testing.DummySocket:
                recorded_timeouts.append(timeout)
                return created_sock

        # 1. Timeout propagation check.
        namespace["socket"] = _FakeSocketModule
        connect_fn = cast(Callable[[], _HmacClientChannel], namespace["_connect"])
        with pytest.raises(ValueError):
            connect_fn()
        assert recorded_timeouts == [4.5]
        assert created_sock.closed is True

        # 2. Construct an established client channel directly for deterministic wire-fault parity checks.
        hmac_cls = cast(type[object], namespace["_HmacChannel"])

        def _make_established_client(sock: testing.DummySocket) -> tuple[_HmacClientChannel, bytes]:
            key = b"secret"
            chan = cast(_HmacClientChannel, hmac_cls(sock, key))  # type: ignore[call-arg]
            transcript = b"DECLHMAC1" + b"\x01" * 32 + b"\x02" * 32
            i2r = hmac.new(key, b"declusor-hmac-kdf-i2r" + transcript, hashlib.sha256).digest()
            r2i = hmac.new(key, b"declusor-hmac-kdf-r2i" + transcript, hashlib.sha256).digest()
            chan_dict = chan.__dict__
            chan_dict["_sk"] = i2r
            chan_dict["_rk"] = r2i
            chan_dict["_est"] = True
            return chan, r2i

        def _make_frame(recv_key: bytes, counter: int, payload: bytes) -> bytes:
            prefix = struct.pack(">8sQI", b"DHMACFR1", counter, len(payload))
            hdr_tag = hmac.new(recv_key, b"hdr" + prefix, hashlib.sha256).digest()[:16]
            header = prefix + hdr_tag
            body_tag = hmac.new(recv_key, b"frm" + header + payload, hashlib.sha256).digest()
            return header + payload + body_tag

        # 2a. Clean 0-byte EOF at frame boundary.
        eof_sock = testing.DummySocket()
        eof_chan, _ = _make_established_client(eof_sock)
        assert eof_chan.read_exact(5) is None
        assert eof_chan.read(16) == b""

        # 2b. Truncated 10-byte frame header closes channel and raises EOFError.
        trunc_sock = testing.DummySocket(incoming_bytes=b"DHMACFR1\x00\x00")
        trunc_chan, _ = _make_established_client(trunc_sock)
        with pytest.raises(EOFError):
            trunc_chan.read_exact(5)
        assert trunc_chan._est is False
        assert trunc_sock.closed is True

        # 2c. Authenticated buffered bytes preserved on clean frame-boundary EOF.
        buf_sock = testing.DummySocket()
        buf_chan, buf_rk = _make_established_client(buf_sock)
        buf_sock.feed(_make_frame(buf_rk, 0, b"1234567890"))
        assert buf_chan.read_exact(4) == b"1234"
        with pytest.raises(EOFError):
            buf_chan.read_exact(10)
        assert buf_chan.read_exact(6) == b"567890"
        assert max(buf_sock.recv_calls) <= 4096

        # 2d. Forged header MAC, tampered body MAC, invalid counter, and sendall error fail closed.
        for bad_bytes in (
            struct.pack(">8sQI16s", b"DHMACFR1", 0, 4, b"\x00" * 16),
            _make_frame(buf_rk, 0, b"abcd")[:-1] + b"\xff",
            _make_frame(buf_rk, 9, b"abcd"),
        ):
            bad_sock = testing.DummySocket(incoming_bytes=bad_bytes)
            bad_chan, _ = _make_established_client(bad_sock)
            with pytest.raises(ValueError):
                bad_chan.read_exact(4)
            assert bad_chan._est is False
            assert bad_chan._buf == bytearray()
            assert bad_sock.closed is True

        err_sock = testing.DummySocket()
        err_sock.sendall_error = OSError("broken pipe")
        err_chan, _ = _make_established_client(err_sock)
        with pytest.raises(OSError, match="broken pipe"):
            err_chan.write(b"x")
        assert err_chan._est is False
        assert err_sock.closed is True

        # 2e. Counter overflow guard closes channel and raises ValueError.
        ovf_sock = testing.DummySocket()
        ovf_chan, _ = _make_established_client(ovf_sock)
        ovf_chan._sc = 1 << 64
        with pytest.raises(ValueError, match="counter exhausted"):
            ovf_chan.write(b"x")
        assert ovf_chan._est is False
        assert ovf_sock.closed is True

        # Ensure server class imports cleanly alongside client channel test.
        assert HmacTransport is not None
        assert threading.Lock is not None

    def test_wrap_transport__timeout_propagation__applies_only_when_configured(self) -> None:
        """wrap_transport applies TransportConfig.timeout when set and preserves existing timeout when None."""

        cfg_with_timeout = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({}), timeout=4.5)
        base_with = testing.DummyTransport()
        base_with.timeout = 1.0
        HmacTransportExtension.build_runtime(cfg_with_timeout).wrap_transport(base_with)
        assert base_with.timeout == 4.5

        cfg_without_timeout = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({}), timeout=None)
        base_without = testing.DummyTransport()
        base_without.timeout = 2.0
        HmacTransportExtension.build_runtime(cfg_without_timeout).wrap_transport(base_without)
        assert base_without.timeout == 2.0

    def test_configure_parser__transport_key_help__documents_random_session_key_default(self) -> None:
        """Help text for --transport-key documents random 32-byte session key generation."""

        import argparse

        parser = argparse.ArgumentParser(prog="declusor")
        HmacTransportExtension.configure_parser(parser)
        help_text = parser.format_help()

        assert "default:" in help_text
        assert "random 32-byte session key" in help_text

    def test_build_runtime__omitted_key__generates_distinct_32_byte_keys(self) -> None:
        """Omitting transport_key generates a fresh random 32-byte session key per runtime."""

        from declusor_transport_hmac.transport import HmacTransportRuntime

        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({}))
        runtime_a = HmacTransportExtension.build_runtime(cfg)
        runtime_b = HmacTransportExtension.build_runtime(cfg)

        assert isinstance(runtime_a, HmacTransportRuntime)
        assert isinstance(runtime_b, HmacTransportRuntime)
        assert len(runtime_a.key) == 32
        assert len(runtime_b.key) == 32
        assert runtime_a.key != runtime_b.key
