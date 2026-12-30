"""Unit tests for the directional SHA-256 keyed XOR stream obfuscation transport."""

import hashlib
import threading

import pytest
from declusor import config, testing

from declusor_transport_xor import XorTransport


def _expected_key(key: bytes, direction: bytes) -> bytes:
    return hashlib.sha256(direction + key).digest()


class TestXorTransportLifecycle:
    """Tests for XorTransport initialization, properties, and lifecycle management."""

    def test_xor_transport_init__valid_key__initializes_offsets_to_zero(self) -> None:
        """Verify successful initialization with key sets stream offsets to zero."""

        raw = testing.DummyTransport()
        xor_trans = XorTransport(raw, b"secret-key")

        assert xor_trans._write_offset == 0
        assert xor_trans._read_offset == 0

    def test_xor_transport_init__empty_key__raises_value_error(self) -> None:
        """Verify initialization rejects empty key with ValueError."""

        raw = testing.DummyTransport()

        with pytest.raises(ValueError, match="XOR key cannot be empty"):
            XorTransport(raw, b"")

    def test_xor_transport__invalid_role__raises_value_error(self) -> None:
        """Reject unsupported XOR direction roles."""

        raw = testing.DummyTransport()

        with pytest.raises(ValueError, match="Unsupported XOR role"):
            XorTransport(raw, b"key", role="invalid")  # type: ignore[arg-type]

    def test_xor_transport__metadata__exposes_transport_identifier(self) -> None:
        """Expose read-only metadata identifying the directional XOR transport."""

        raw = testing.DummyTransport()
        xor_trans = XorTransport(raw, b"key")

        assert xor_trans.metadata["Transport"] == "xor-sha256-stream"

    def test_xor_transport_close__open_transport__closes_underlying_transport(self) -> None:
        """Verify close delegates directly to the underlying transport."""

        raw = testing.DummyTransport()
        xor_trans = XorTransport(raw, b"key")

        xor_trans.close()

        assert xor_trans.is_closed
        assert raw.is_closed


class TestXorTransportEgress:
    """Tests for XorTransport write operations and egress encryption."""

    def test_xor_transport_write__empty_bytes__is_noop_without_forwarding_or_advancing_offset(self) -> None:
        """Verify write(b'') does not transmit to underlying or advance write offset."""

        raw = testing.DummyTransport()
        xor_trans = XorTransport(raw, b"key")

        xor_trans.write(b"")

        assert raw.written_bytes == b""
        assert xor_trans._write_offset == 0

    def test_xor_transport_write__non_empty_bytes__forwards_encrypted_bytes_to_underlying(self) -> None:
        """Verify write encrypts bytes with derived directional key and advances offset."""

        raw = testing.DummyTransport()
        key = b"K"
        xor_trans = XorTransport(raw, key, role="responder")
        write_key = _expected_key(key, b"xor-r2i:")

        xor_trans.write(b"A")

        assert raw.written_bytes == bytes([ord("A") ^ write_key[0]])
        assert xor_trans._write_offset == 1

    def test_xor_transport_write__multiple_chunks__advances_write_offset_across_key_boundaries(self) -> None:
        """Verify sequential writes maintain continuous derived keystream alignment."""

        raw = testing.DummyTransport()
        key = b"KEY"
        xor_trans = XorTransport(raw, key, role="initiator")
        write_key = _expected_key(key, b"xor-i2r:")

        xor_trans.write(b"AB")
        assert xor_trans._write_offset == 2

        xor_trans.write(b"CD" * 17)
        assert xor_trans._write_offset == (2 + 34) % len(write_key)

        plaintext = b"AB" + b"CD" * 17
        expected = bytes(b ^ write_key[i % len(write_key)] for i, b in enumerate(plaintext))
        assert raw.written_bytes == expected

    def test_xor_transport__directional_keystreams__c2s_and_s2c_ciphertexts_do_not_cancel_at_offset_zero(self) -> None:
        """Initiator and responder use distinct directional keystreams starting at offset 0."""

        raw_i = testing.DummyTransport()
        raw_r = testing.DummyTransport()
        key = b"shared-directional-secret"
        initiator = XorTransport(raw_i, key, role="initiator")
        responder = XorTransport(raw_r, key, role="responder")

        initiator.write(b"AAAA")
        responder.write(b"BBBB")

        c_i2r = raw_i.written_bytes
        c_r2i = raw_r.written_bytes
        assert len(c_i2r) == 4
        assert len(c_r2i) == 4
        assert bytes(a ^ b for a, b in zip(c_i2r, c_r2i, strict=True)) != bytes([ord("A") ^ ord("B")] * 4)

    def test_xor_transport_write__closed_transport_with_empty_bytes__raises_connection_closed(self) -> None:
        """Verify write(b'') on a closed XOR transport fails fast with ConnectionClosed."""

        raw = testing.DummyTransport()
        raw.close()
        xor_trans = XorTransport(raw, b"key")

        with pytest.raises(config.ConnectionClosed, match="Cannot write to closed transport"):
            xor_trans.write(b"")

    def test_xor_transport_write__underlying_error__propagates_exception(self) -> None:
        """Verify exceptions raised by underlying transport write propagate outwards."""

        raw = testing.DummyTransport()
        raw.close()
        xor_trans = XorTransport(raw, b"key")

        with pytest.raises(config.ConnectionClosed, match="Cannot write to closed transport"):
            xor_trans.write(b"payload")


class TestXorTransportIngress:
    """Tests for XorTransport read operations and ingress decryption."""

    def test_xor_transport_read__eof_empty_bytes__returns_empty_bytes_without_advancing_offset(self) -> None:
        """Verify read on EOF returns empty bytes without advancing read offset."""

        raw = testing.DummyTransport(incoming_data=b"")
        xor_trans = XorTransport(raw, b"key")

        data = xor_trans.read(1024)

        assert data == b""
        assert xor_trans._read_offset == 0

    def test_xor_transport_read__encrypted_chunk__decrypts_and_advances_read_offset(self) -> None:
        """Verify read decrypts ciphertext chunk with derived ingress key and advances read offset."""

        key = b"KEY"
        read_key = _expected_key(key, b"xor-i2r:")
        ciphertext = bytes([ord("A") ^ read_key[0]])
        raw = testing.DummyTransport(incoming_data=ciphertext)
        xor_trans = XorTransport(raw, key, role="responder")

        decrypted = xor_trans.read(1024)

        assert decrypted == b"A"
        assert xor_trans._read_offset == 1

    def test_xor_transport_read__multiple_chunks__advances_read_offset_across_key_boundaries(self) -> None:
        """Verify multiple read chunks decrypt seamlessly across key wraparound boundaries."""

        raw_a, raw_b = testing.create_memory_transport_pair()
        try:
            key = b"KEY"
            xor_writer = XorTransport(raw_a, key, role="initiator")
            xor_reader = XorTransport(raw_b, key, role="responder")

            payload = b"A" * 17 + b"B" * 23
            xor_writer.write(payload)

            part1 = xor_reader.read(19)
            part2 = xor_reader.read(21)

            assert part1 + part2 == payload
            assert xor_reader._read_offset == len(payload) % 32
        finally:
            raw_a.close()
            raw_b.close()

    def test_xor_transport_read__default_max_bytes__reads_up_to_4096_bytes(self) -> None:
        """Verify default argument for read requests up to 4096 bytes."""

        raw = testing.DummyTransport(incoming_data=b"\x00" * 10)
        xor_trans = XorTransport(raw, b"\x00")

        result = xor_trans.read()

        assert len(result) == 10

    def test_xor_transport_read__invalid_max_bytes__raises_type_or_value_error(self) -> None:
        """Verify boolean/non-integer max_bytes raise TypeError and non-positive values raise ValueError."""

        raw = testing.DummyTransport(incoming_data=b"abc")
        xor_trans = XorTransport(raw, b"key")

        with pytest.raises(TypeError, match="must be an integer"):
            xor_trans.read(True)

        with pytest.raises(TypeError, match="must be an integer"):
            xor_trans.read("4")  # type: ignore[arg-type]

        with pytest.raises(ValueError, match="must be positive"):
            xor_trans.read(0)

    def test_xor_transport_read__underlying_error__propagates_exception(self) -> None:
        """Verify exceptions raised by underlying transport read propagate outwards."""

        raw = testing.DummyTransport()
        raw.close()
        xor_trans = XorTransport(raw, b"key")

        with pytest.raises(config.ConnectionClosed, match="Cannot read from closed transport"):
            xor_trans.read(1024)

    def test_xor_transport__read_exact_partial_timeout__closes_fail_closed(self) -> None:
        """Timeout mid-way through read_exact closes XorTransport to avoid keystream desync."""

        class _PartialTimeoutTransport(testing.DummyTransport):
            def __init__(self) -> None:
                super().__init__(incoming_chunks=[b"1234"])
                self._calls = 0

            def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
                self._calls += 1
                if self._calls == 2:
                    raise config.ConnectionTimeoutError("mid-read timeout")
                return super().read(max_bytes)

        raw = _PartialTimeoutTransport()
        xor_trans = XorTransport(raw, b"secret-key")

        with pytest.raises(config.ConnectionTimeoutError, match="mid-read timeout"):
            xor_trans.read_exact(8)

        assert xor_trans.is_closed is True


class TestXorTransportEndToEnd:
    """Tests for full bidirectional streaming, fragmentation, and keystream isolation."""

    def test_xor_transport_roundtrip__direct_payload__recovers_exact_plaintext(
        self,
        memory_transport_pair: tuple[testing.MemoryTransport, testing.MemoryTransport],
    ) -> None:
        """Verify complete roundtrip transmission recovers identical plaintext."""

        client_raw, server_raw = memory_transport_pair
        key = b"test-secret-cipher-key"
        client = XorTransport(client_raw, key, role="initiator")
        server = XorTransport(server_raw, key, role="responder")

        message = b"Security payload test through encrypted transport"
        client.write(message)

        decrypted = server.read(len(message))
        assert decrypted == message

    def test_xor_transport_roundtrip__arbitrary_fragmentation__recovers_exact_plaintext(
        self,
        memory_transport_pair: tuple[testing.MemoryTransport, testing.MemoryTransport],
    ) -> None:
        """Verify mismatched write and read chunk sizes preserve continuous keystream alignment."""

        client_raw, server_raw = memory_transport_pair
        key = b"prime_len_key_7"
        client = XorTransport(client_raw, key, role="initiator")
        server = XorTransport(server_raw, key, role="responder")

        chunk1 = b"ABCDEFGHIJ"
        chunk2 = b"1234567890!@#$%^"
        chunk3 = b"Ending stream segment"

        client.write(chunk1)
        client.write(chunk2)
        client.write(chunk3)

        part1 = server.read_exact(5)
        part2 = server.read_exact(15)
        part3 = server.read_exact(27)

        assert part1 + part2 + part3 == chunk1 + chunk2 + chunk3

    def test_xor_transport_roundtrip__offsets_independence__egress_and_ingress_do_not_interfere(
        self,
        memory_transport_pair: tuple[testing.MemoryTransport, testing.MemoryTransport],
    ) -> None:
        """Verify egress writing and ingress reading maintain isolated offsets on the same transport instance."""

        node_a_raw, node_b_raw = memory_transport_pair
        key = b"duplex_key"
        node_a = XorTransport(node_a_raw, key, role="initiator")
        node_b = XorTransport(node_b_raw, key, role="responder")

        node_a.write(b"HELLO")
        assert node_a._write_offset == 5
        assert node_a._read_offset == 0

        assert node_b.read(5) == b"HELLO"
        assert node_b._read_offset == 5
        assert node_b._write_offset == 0

        node_b.write(b"ECHO")
        assert node_b._write_offset == 4
        assert node_b._read_offset == 5

        assert node_a.read(4) == b"ECHO"
        assert node_a._read_offset == 4
        assert node_a._write_offset == 5

    def test_xor_transport_write__transport_write_timeout__closes_transport_fail_closed(self) -> None:
        """Timeout or error during XOR write closes the transport to prevent keystream desync."""

        raw = testing.DummyTransport()
        raw.simulate_error_on_next_write(config.ConnectionTimeoutError("xor write timeout"))
        xor_trans = XorTransport(raw, b"secret-key")

        with pytest.raises(config.ConnectionTimeoutError, match="xor write timeout"):
            xor_trans.write(b"payload")

        assert xor_trans.is_closed

    def test_xor_transport__concurrent_read_write_close__preserves_stream_integrity(self) -> None:
        """Concurrent writes, reads, and close maintain coherent stream offsets without errors."""

        client_raw, server_raw = testing.create_memory_transport_pair()
        key = b"concurrent-xor-key"
        initiator = XorTransport(client_raw, key, role="initiator")
        responder = XorTransport(server_raw, key, role="responder")
        errors: list[BaseException] = []
        received = bytearray()

        def writer() -> None:
            try:
                for i in range(40):
                    initiator.write(f"msg-{i:02d}|".encode())
            except BaseException as exc:
                errors.append(exc)

        def reader() -> None:
            try:
                target = 40 * 7
                while len(received) < target:
                    chunk = responder.read(16)
                    if not chunk:
                        break
                    received.extend(chunk)
            except BaseException as exc:
                errors.append(exc)

        t_write = threading.Thread(target=writer, daemon=True)
        t_read = threading.Thread(target=reader, daemon=True)
        t_write.start()
        t_read.start()
        t_write.join(timeout=3.0)
        t_read.join(timeout=3.0)

        try:
            assert not t_write.is_alive()
            assert not t_read.is_alive()
            assert errors == []
            assert bytes(received) == b"".join(f"msg-{i:02d}|".encode() for i in range(40))
        finally:
            initiator.close()
            responder.close()
