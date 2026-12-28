"""Unit tests for pure wire framing, length-prefixing, and ephemeral delimiter utilities."""

import struct

import pytest

from declusor import config, util


class TestTlvFraming:
    """Verify TLV frame packing and header unpacking invariants."""

    def test_pack_and_unpack__roundtrip__preserves_channel_and_length(self) -> None:
        """Packed TLV frame encodes channel and payload length cleanly."""

        payload = b"hello world"

        frame = util.pack_tlv_frame(int(config.ChannelType.STDOUT), payload)
        channel, length = util.unpack_tlv_header(frame[: util.TLV_HEADER_SIZE])

        assert channel == int(config.ChannelType.STDOUT)
        assert length == len(payload)
        assert frame[util.TLV_HEADER_SIZE :] == payload

    def test_pack_tlv_frame__invalid_channel_or_oversized_payload__raises_error(self) -> None:
        """Reject boolean channels, out-of-range channel IDs, non-positive max_size, and oversized payloads."""

        with pytest.raises(TypeError, match="integer"):
            util.pack_tlv_frame(True, b"x")

        with pytest.raises(TypeError, match="must be bytes"):
            util.pack_tlv_frame(1, "not-bytes")  # type: ignore[arg-type]

        with pytest.raises(ValueError, match="0 and 255"):
            util.pack_tlv_frame(256, b"x")

        with pytest.raises(ValueError, match="max_size"):
            util.pack_tlv_frame(1, b"x", max_size=0)

        with pytest.raises(ValueError, match="maximum limit"):
            util.pack_tlv_frame(1, b"12345", max_size=4)

    def test_unpack_tlv_header__invalid_header_or_oversized_length__raises_value_error(self) -> None:
        """Reject truncated headers, non-positive max_size, and declared lengths above max_size."""

        with pytest.raises(ValueError, match="exactly 5 bytes"):
            util.unpack_tlv_header(b"\x01\x00")

        with pytest.raises(ValueError, match="max_size"):
            util.unpack_tlv_header(b"\x01\x00\x00\x00\x01", max_size=0)

        oversized = struct.pack(util.TLV_HEADER_FORMAT, 1, 100)
        with pytest.raises(ValueError, match="maximum limit"):
            util.unpack_tlv_header(oversized, max_size=50)


class TestLengthPrefixAndDelimiter:
    """Verify 4-byte length prefixing, null-free checks, and ephemeral EOF delimiters."""

    def test_pack_length_prefixed__valid_and_oversized__enforces_bounds(self) -> None:
        """Length-prefixed payload includes 4-byte big-endian size and rejects oversized input."""

        packed = util.pack_length_prefixed(b"abc")

        assert len(packed) == util.LENGTH_PREFIX_SIZE + 3
        assert struct.unpack(util.LENGTH_PREFIX_FORMAT, packed[: util.LENGTH_PREFIX_SIZE])[0] == 3
        assert packed[util.LENGTH_PREFIX_SIZE :] == b"abc"

        with pytest.raises(TypeError, match="must be bytes"):
            util.pack_length_prefixed("not-bytes")  # type: ignore[arg-type]

        with pytest.raises(ValueError, match="max_size"):
            util.pack_length_prefixed(b"a", max_size=0)

        with pytest.raises(ValueError, match="maximum limit"):
            util.pack_length_prefixed(b"abcd", max_size=3)

    def test_format_ephemeral_delimiter__valid_and_invalid_nonces__validates_strictly(self) -> None:
        """Accept ASCII nonces and reject empty, non-ASCII, null-byte, whitespace, or bad-type nonces."""

        assert util.format_ephemeral_delimiter("abc123") == b"__DECLUSOR_EOF_abc123__"
        assert util.format_ephemeral_delimiter(b"xyz") == b"__DECLUSOR_EOF_xyz__"

        with pytest.raises(ValueError, match="empty"):
            util.format_ephemeral_delimiter("")

        with pytest.raises(ValueError, match="ASCII"):
            util.format_ephemeral_delimiter("café")

        with pytest.raises(ValueError, match="ASCII"):
            util.format_ephemeral_delimiter(b"\xff")

        with pytest.raises(ValueError, match="null"):
            util.format_ephemeral_delimiter("ab\x00cd")

        with pytest.raises(ValueError, match="whitespace"):
            util.format_ephemeral_delimiter("ab cd")

        with pytest.raises(TypeError, match="bytes or str"):
            util.format_ephemeral_delimiter(123)  # type: ignore[arg-type]

    def test_validate_null_free__rejects_embedded_null_byte(self) -> None:
        """Return clean bytes unchanged and reject any payload containing \\x00."""

        assert util.validate_null_free(b"echo ok\n") == b"echo ok\n"

        with pytest.raises(ValueError, match="null"):
            util.validate_null_free(b"echo\x00ok", label="Command")

    def test_framing__bool_max_size__raises_type_error(self) -> None:
        """Reject boolean max_size across TLV and length-prefixed framing helpers."""

        with pytest.raises(TypeError, match="integer"):
            util.pack_tlv_frame(1, b"x", max_size=True)

        with pytest.raises(TypeError, match="integer"):
            util.unpack_tlv_header(b"\x01\x00\x00\x00\x01", max_size=True)

        with pytest.raises(TypeError, match="integer"):
            util.pack_length_prefixed(b"x", max_size=True)
