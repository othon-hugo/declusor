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

        # 1. Invalid frame magic
        init_a, resp_a, raw_a, _ = _establish_pair()
        try:
            raw_a.write(struct.pack(">8sQI", b"BADMAGIC", 0, 1) + b"x" + b"\x00" * 32)
            with pytest.raises(config.ConnectionError, match="magic"):
                resp_a.read(16)
            assert resp_a.is_closed
        finally:
            init_a.close()
            resp_a.close()

        # 2. Tampered payload byte
        init_b, resp_b, raw_b, _ = _establish_pair()
        try:
            fake_header = struct.pack(">8sQI", b"DHMACFR1", 0, 4)
            raw_b.write(fake_header + b"evil" + b"\xaa" * 32)
            with pytest.raises(config.ConnectionError, match="authentication failed"):
                resp_b.read(16)
            assert resp_b.is_closed
        finally:
            init_b.close()
            resp_b.close()

        # 3. Unexpected / replayed counter
        init_c, resp_c, raw_c, _ = _establish_pair()
        try:
            wrong_counter_header = struct.pack(">8sQI", b"DHMACFR1", 5, 1)
            raw_c.write(wrong_counter_header + b"a" + b"\x00" * 32)
            with pytest.raises(config.ConnectionError, match="counter"):
                resp_c.read(16)
            assert resp_c.is_closed
        finally:
            init_c.close()
            resp_c.close()

    def test_read__oversized_frame_header__fails_before_reading_body(self) -> None:
        """Oversized length header aborts immediately and closes the transport."""

        initiator, responder, raw_initiator, _ = _establish_pair()

        try:
            oversized_header = struct.pack(">8sQI", b"DHMACFR1", 0, config.MAX_TLV_FRAME_SIZE + 1)
            raw_initiator.write(oversized_header)

            with pytest.raises(config.ConnectionError, match="exceeds maximum"):
                responder.read(16)

            assert responder.is_closed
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
            header = responder._FRAME_HEADER.pack(responder._FRAME_MAGIC, 0, 0)
            tag = util.compute_hmac_sha256(b"test-shared-secret", b"initiator-frame", header, b"")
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
        """Timeout after receiving a frame header closes the transport to avoid desynchronization."""

        initiator, responder, raw_initiator, raw_responder = _establish_pair()

        try:
            header = responder._FRAME_HEADER.pack(responder._FRAME_MAGIC, 0, 8)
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
