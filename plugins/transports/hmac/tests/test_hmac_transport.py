"""Tests for the standard-library HMAC transport layer."""

import struct
import threading

import pytest
from declusor import config, testing, util

from declusor_transport_hmac import HmacTransport


def _establish_pair(
    key: bytes = b"test-shared-secret",
) -> tuple[HmacTransport, HmacTransport, testing.MemoryTransport, testing.MemoryTransport]:
    """Establish an initiator/responder pair over memory transports."""

    initiator_raw, responder_raw = testing.create_memory_transport_pair()
    initiator = HmacTransport(initiator_raw, key, role="initiator")
    responder = HmacTransport(responder_raw, key, role="responder")
    errors: list[BaseException] = []

    def run(layer: HmacTransport) -> None:
        try:
            layer.establish()
        except BaseException as error:
            errors.append(error)

    initiator_thread = threading.Thread(target=run, args=(initiator,), daemon=True)
    responder_thread = threading.Thread(target=run, args=(responder,), daemon=True)
    initiator_thread.start()
    responder_thread.start()
    initiator_thread.join(timeout=2.0)
    responder_thread.join(timeout=2.0)

    assert not initiator_thread.is_alive()
    assert not responder_thread.is_alive()
    assert errors == []
    assert initiator.is_established
    assert responder.is_established

    return initiator, responder, initiator_raw, responder_raw


class TestHmacTransport:
    """Verify mutual authentication, frame integrity, EOF semantics, and lifecycle."""

    def test_establish__matching_keys__authenticates_both_endpoints(self) -> None:
        """Matching keys complete the mutual handshake and stream authenticated bytes."""

        initiator, responder, _, _ = _establish_pair()

        try:
            initiator.write(b"authenticated payload")
            assert responder.read(4) == b"auth"
            assert responder.read(1024) == b"enticated payload"
        finally:
            initiator.close()
            responder.close()

    def test_establish__calls_underlying_layer_establish(self) -> None:
        """Verify HmacTransport.establish() delegates to super().establish() for stacking."""

        base = testing.DummyTransport()
        wrapped_base = testing.DummyTransportLayer(base)
        layer = HmacTransport(wrapped_base, b"secret", role="initiator")

        with pytest.raises(config.ConnectionError):
            layer.establish()

        assert wrapped_base.establish_calls == 1

    def test_establish__different_keys__rejects_peer(self) -> None:
        """Different keys cannot complete the handshake."""

        initiator_raw, responder_raw = testing.create_memory_transport_pair()
        initiator = HmacTransport(initiator_raw, b"initiator-key", role="initiator")
        responder = HmacTransport(responder_raw, b"responder-key", role="responder")
        errors: list[BaseException] = []

        def run(layer: HmacTransport) -> None:
            try:
                layer.establish()
            except BaseException as error:
                errors.append(error)

        threads = [
            threading.Thread(target=run, args=(initiator,), daemon=True),
            threading.Thread(target=run, args=(responder,), daemon=True),
        ]

        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=2.0)

            assert len(errors) == 2
            assert all(isinstance(error, config.ConnectionError) for error in errors)
        finally:
            initiator.close()
            responder.close()

    def test_read__clean_eof_at_frame_boundary__returns_empty_bytes(self) -> None:
        """Clean remote closure before any header byte returns b'' rather than raising."""

        initiator, responder, _, _ = _establish_pair()

        try:
            initiator.close()
            assert responder.read(64) == b""
        finally:
            responder.close()

    def test_read__truncated_frame_header__raises_connection_closed(self) -> None:
        """Partial header bytes before EOF raise ConnectionClosed."""

        initiator, responder, initiator_raw, _ = _establish_pair()

        try:
            initiator_raw.write(b"DHMAC")
            initiator_raw.close()

            with pytest.raises(config.ConnectionClosed):
                responder.read(64)
        finally:
            initiator.close()
            responder.close()

    def test_read__tampered_payload_or_invalid_magic_or_replay__closes_and_raises(self) -> None:
        """Tampered MACs, invalid magic headers, and replayed frame counters fail closed."""

        # 1. Invalid frame magic (with valid header MAC so post-MAC check executes)
        init_a, resp_a, raw_a, _ = _establish_pair()
        try:
            bad_prefix = struct.pack(">8sQI", b"BADMAGIC", 0, 1)
            bad_header = bad_prefix + resp_a._header_tag(init_a._send_key, bad_prefix)
            raw_a.write(bad_header + b"x" + b"\x00" * 32)
            with pytest.raises(config.ConnectionError, match="magic"):
                resp_a.read(16)
            assert resp_a.is_closed
        finally:
            init_a.close()
            resp_a.close()

        # 2. Tampered payload byte (with valid header MAC)
        init_b, resp_b, raw_b, _ = _establish_pair()
        try:
            prefix_b = struct.pack(">8sQI", b"DHMACFR1", 0, 4)
            header_b = prefix_b + resp_b._header_tag(init_b._send_key, prefix_b)
            raw_b.write(header_b + b"evil" + b"\xaa" * 32)
            with pytest.raises(config.ConnectionError, match="authentication failed"):
                resp_b.read(16)
            assert resp_b.is_closed
        finally:
            init_b.close()
            resp_b.close()

        # 3. Unexpected / replayed counter (with valid header MAC)
        init_c, resp_c, raw_c, _ = _establish_pair()
        try:
            prefix_c = struct.pack(">8sQI", b"DHMACFR1", 5, 1)
            header_c = prefix_c + resp_c._header_tag(init_c._send_key, prefix_c)
            raw_c.write(header_c + b"a" + b"\x00" * 32)
            with pytest.raises(config.ConnectionError, match="counter"):
                resp_c.read(16)
            assert resp_c.is_closed
        finally:
            init_c.close()
            resp_c.close()

    def test_read__cross_session_frame_replay_with_same_psk__rejected_fail_closed(self) -> None:
        """Authenticated frame captured from session 1 is rejected in session 2 sharing the same PSK."""

        init_1, resp_1, raw_init_1, raw_resp_1 = _establish_pair(key=b"shared-psk")
        try:
            init_1.write(b"command-from-session-1")
            captured_wire = raw_resp_1.read(4096)
            assert captured_wire
        finally:
            init_1.close()
            resp_1.close()

        init_2, resp_2, raw_init_2, _ = _establish_pair(key=b"shared-psk")
        try:
            raw_init_2.write(captured_wire)
            with pytest.raises(config.ConnectionError, match="header authentication failed"):
                resp_2.read(64)
            assert resp_2.is_closed is True
        finally:
            init_2.close()
            resp_2.close()

    def test_read__unauthenticated_oversized_header_dos__rejected_at_36_bytes_without_reading_body(self) -> None:
        """Forged 36-byte header claiming 64 MiB is rejected immediately before reading any body bytes."""

        initiator, responder, raw_initiator, _ = _establish_pair()

        try:
            forged_header = struct.pack(">8sQI16s", b"DHMACFR1", 0, 64 * 1024 * 1024, b"\x00" * 16)
            raw_initiator.write(forged_header)

            with pytest.raises(config.ConnectionError, match="header authentication failed"):
                responder.read(16)

            assert responder.is_closed is True
        finally:
            initiator.close()
            responder.close()

    def test_read__oversized_frame_header__fails_before_reading_body(self) -> None:
        """Signed header exceeding DEFAULT_TRANSPORT_FRAME_SIZE aborts immediately and closes transport."""

        initiator, responder, raw_initiator, _ = _establish_pair()

        try:
            prefix = struct.pack(">8sQI", b"DHMACFR1", 0, config.DEFAULT_TRANSPORT_FRAME_SIZE + 1)
            oversized_header = prefix + responder._header_tag(initiator._send_key, prefix)
            raw_initiator.write(oversized_header)

            with pytest.raises(config.ConnectionError, match="exceeds maximum"):
                responder.read(16)

            assert responder.is_closed
        finally:
            initiator.close()
            responder.close()

    def test_write__payload_larger_than_64kib__chunks_across_multiple_authenticated_frames(self) -> None:
        """Payloads larger than 64 KiB are split into sequential authenticated frames."""

        initiator, responder, raw_initiator, _ = _establish_pair()
        recorded_writes: list[bytes] = []
        original_write = raw_initiator.write

        def tracking_write(data: bytes) -> None:
            recorded_writes.append(data)
            original_write(data)

        raw_initiator.write = tracking_write  # type: ignore[method-assign]
        payload = bytes(i % 256 for i in range(200_000))

        try:
            initiator.write(payload)
            assert len(recorded_writes) == 4
            max_wire_frame = 36 + config.DEFAULT_TRANSPORT_FRAME_SIZE + 32
            assert all(len(frame) <= max_wire_frame for frame in recorded_writes)
            assert responder.read_exact(len(payload)) == payload
        finally:
            initiator.close()
            responder.close()

    def test_close__clears_pending_buffer_and_resets_established(self) -> None:
        """Closing clears buffered plaintext and marks the transport unestablished."""

        initiator, responder, _, _ = _establish_pair()

        try:
            initiator.write(b"secret buffered data")
            assert responder.read(6) == b"secret"
            responder.close()

            assert not responder.is_established
            assert responder._pending_payload == bytearray()
        finally:
            initiator.close()

    def test_write__before_establish__raises_connection_error(self) -> None:
        """Application data cannot be sent before mutual authentication."""

        raw, _ = testing.create_memory_transport_pair()
        layer = HmacTransport(raw, b"test-key", role="initiator")

        try:
            with pytest.raises(config.ConnectionError, match="has not been established"):
                layer.write(b"payload")
        finally:
            raw.close()

    def test_repr__redacts_secret_key(self) -> None:
        """__repr__ never exposes the pre-shared HMAC key material."""

        raw, _ = testing.create_memory_transport_pair()
        layer = HmacTransport(raw, b"super-secret-value", role="initiator")

        try:
            assert "super-secret-value" not in repr(layer)
            assert "<redacted>" in repr(layer)
        finally:
            raw.close()

    def test_init__empty_key_or_invalid_role__raises_value_error(self) -> None:
        """Reject unusable HMAC configuration early."""

        raw, _ = testing.create_memory_transport_pair()

        try:
            with pytest.raises(ValueError, match="key cannot be empty"):
                HmacTransport(raw, b"", role="initiator")

            with pytest.raises(ValueError, match="Unsupported HMAC role"):
                HmacTransport(raw, b"key", role="unknown")  # type: ignore[arg-type]
        finally:
            raw.close()

    def test_read__invalid_max_bytes__raises_type_or_value_error(self) -> None:
        """Reject boolean/non-integer max_bytes with TypeError and non-positive values with ValueError."""

        initiator, responder, _, _ = _establish_pair()

        try:
            with pytest.raises(TypeError, match="must be an integer"):
                responder.read(True)

            with pytest.raises(TypeError, match="must be an integer"):
                responder.read("16")  # type: ignore[arg-type]

            with pytest.raises(ValueError, match="must be positive"):
                responder.read(0)
        finally:
            initiator.close()
            responder.close()

    def test_read__empty_authenticated_frame__closes_and_raises(self) -> None:
        """Reject zero-length HMAC frames even when MAC is valid to prevent infinite read loops."""

        initiator, responder, raw_initiator, _ = _establish_pair()

        try:
            prefix = struct.pack(">8sQI", responder._FRAME_MAGIC, 0, 0)
            header = prefix + responder._header_tag(initiator._send_key, prefix)
            tag = util.compute_hmac_sha256(initiator._send_key, b"frm", header, b"")
            raw_initiator.write(header + tag)

            with pytest.raises(config.ConnectionError, match="cannot be empty"):
                responder.read(16)

            assert responder.is_closed
        finally:
            initiator.close()
            responder.close()

    def test_read__timeout_at_frame_boundary__keeps_transport_open_for_retry(self) -> None:
        """Timeout before any header byte leaves the transport open and synchronized."""

        initiator, responder, raw_initiator, raw_responder = _establish_pair()

        try:
            raw_responder.timeout = 0.05
            with pytest.raises(config.ConnectionTimeoutError):
                responder.read(16)

            assert not responder.is_closed

            raw_responder.timeout = 1.0
            initiator.write(b"after-timeout")
            assert responder.read(64) == b"after-timeout"
        finally:
            initiator.close()
            responder.close()

    def test_read__timeout_mid_frame__closes_transport_fail_closed(self) -> None:
        """Timeout after receiving a valid frame header closes the transport to avoid desynchronization."""

        initiator, responder, raw_initiator, raw_responder = _establish_pair()

        try:
            prefix = struct.pack(">8sQI", responder._FRAME_MAGIC, 0, 8)
            header = prefix + responder._header_tag(initiator._send_key, prefix)
            raw_initiator.write(header + b"part")
            raw_responder.timeout = 0.05

            with pytest.raises(config.ConnectionTimeoutError):
                responder.read(16)

            assert responder.is_closed
        finally:
            initiator.close()
            responder.close()

    def test_write__transport_write_timeout__closes_transport_fail_closed(self) -> None:
        """Timeout or error during outbound HMAC frame write closes the transport fail-closed."""

        initiator, responder, raw_initiator, _ = _establish_pair()

        try:

            def fail_write(_data: bytes) -> None:
                raise config.ConnectionTimeoutError("outbound write timeout")

            raw_initiator.write = fail_write  # type: ignore[method-assign]

            with pytest.raises(config.ConnectionTimeoutError, match="outbound write timeout"):
                initiator.write(b"payload")

            assert initiator.is_closed
        finally:
            initiator.close()
            responder.close()

    def test_establish__stalled_peer_with_default_handshake_timeout__times_out_and_closes(self) -> None:
        """Stalled handshake peer times out under handshake_timeout and closes fail-closed."""

        _, responder_raw = testing.create_memory_transport_pair()
        responder_raw.timeout = None
        responder = HmacTransport(responder_raw, b"secret", role="responder", handshake_timeout=0.05)

        with pytest.raises(config.ConnectionTimeoutError):
            responder.establish()

        assert responder.is_closed is True

        # Successful handshake restores initial None timeout.
        init_raw, resp_raw = testing.create_memory_transport_pair()
        init_raw.timeout = None
        resp_raw.timeout = None
        init = HmacTransport(init_raw, b"secret", role="initiator", handshake_timeout=1.0)
        resp = HmacTransport(resp_raw, b"secret", role="responder", handshake_timeout=1.0)

        t1 = threading.Thread(target=init.establish, daemon=True)
        t2 = threading.Thread(target=resp.establish, daemon=True)
        t1.start()
        t2.start()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)

        try:
            assert init.is_established and resp.is_established
            assert init_raw.timeout is None
            assert resp_raw.timeout is None
        finally:
            init.close()
            resp.close()

    def test_read_frame_header__initial_connection_error__closes_hmac_transport(self) -> None:
        """ConnectionError on initial header read closes the HMAC transport fail-closed."""

        initiator, responder, _, raw_responder = _establish_pair()

        try:

            def fail_read(_max_bytes: int = config.DEFAULT_BUFFER_SIZE) -> bytes:
                raise config.ConnectionError("socket error during header read")

            raw_responder.read = fail_read  # type: ignore[method-assign]

            with pytest.raises(config.ConnectionError, match="socket error during header read"):
                responder.read(16)

            assert responder.is_closed is True
            assert responder.is_established is False
        finally:
            initiator.close()
            responder.close()

    def test_concurrent_read_write_and_close__never_leaks_pending_payload_or_races_counters(self) -> None:
        """Concurrent full-duplex read/write/close never leaks buffered plaintext or races frame counters."""

        initiator, responder, _, _ = _establish_pair()
        unexpected: list[BaseException] = []

        def writer() -> None:
            try:
                for i in range(40):
                    initiator.write(f"frame-{i:02d}".encode())
            except (config.ConnectionClosed, config.ConnectionError, config.ConnectionTimeoutError):
                return
            except BaseException as exc:
                unexpected.append(exc)

        def reader() -> None:
            try:
                for _ in range(40):
                    chunk = responder.read(4)
                    if not chunk:
                        return
            except (config.ConnectionClosed, config.ConnectionError, config.ConnectionTimeoutError):
                return
            except BaseException as exc:
                unexpected.append(exc)

        t_write = threading.Thread(target=writer, daemon=True)
        t_read = threading.Thread(target=reader, daemon=True)
        t_write.start()
        t_read.start()
        threading.Event().wait(0.01)
        responder.close()
        initiator.close()
        t_write.join(timeout=2.0)
        t_read.join(timeout=2.0)

        assert not t_write.is_alive()
        assert not t_read.is_alive()
        assert unexpected == []
        assert not responder.is_established
        assert responder._pending_payload == bytearray()

    def test_metadata__exposes_hmac_sha256(self) -> None:
        """Expose read-only metadata identifying HMAC-SHA256 transport protection."""

        raw, _ = testing.create_memory_transport_pair()
        layer = HmacTransport(raw, b"secret", role="responder")

        try:
            assert layer.metadata["Transport"] == "hmac-sha256"
        finally:
            layer.close()
