"""Pure wire framing, length-prefixing, and ephemeral stream delimiter utilities."""

import struct
from typing import Final

from declusor import config

__all__ = [
    "EPHEMERAL_EOF_PREFIX",
    "EPHEMERAL_EOF_SUFFIX",
    "LENGTH_PREFIX_FORMAT",
    "LENGTH_PREFIX_SIZE",
    "TLV_HEADER_FORMAT",
    "TLV_HEADER_SIZE",
    "format_ephemeral_delimiter",
    "pack_length_prefixed",
    "pack_tlv_frame",
    "unpack_tlv_header",
    "validate_null_free",
]

TLV_HEADER_FORMAT: Final[str] = ">BI"
"""Big-endian binary struct format for a 1-byte channel ID and 4-byte payload length."""

TLV_HEADER_SIZE: Final[int] = struct.calcsize(TLV_HEADER_FORMAT)
"""Byte size of a packed TLV header (5 bytes)."""

LENGTH_PREFIX_FORMAT: Final[str] = ">I"
"""Big-endian binary struct format for a 4-byte unsigned payload length prefix."""

LENGTH_PREFIX_SIZE: Final[int] = struct.calcsize(LENGTH_PREFIX_FORMAT)
"""Byte size of a packed length prefix (4 bytes)."""

EPHEMERAL_EOF_PREFIX: Final[bytes] = b"__DECLUSOR_EOF_"
"""Prefix token for ephemeral end-of-output stream delimiters."""

EPHEMERAL_EOF_SUFFIX: Final[bytes] = b"__"
"""Suffix token for ephemeral end-of-output stream delimiters."""

_MAX_CHANNEL_ID: Final[int] = 255


def pack_tlv_frame(
    channel: int,
    payload: bytes,
    /,
    *,
    max_size: int = config.MAX_TLV_FRAME_SIZE,
) -> bytes:
    """Pack a channel identifier and payload bytes into a length-prefixed TLV frame.

    Args:
        channel: Unsigned 8-bit channel identifier (0..255).
        payload: Frame payload bytes.
        max_size: Maximum permitted payload byte length.

    Returns:
        Complete framed bytes (5-byte header + payload).

    Raises:
        TypeError: If ``channel`` is not an int (or is a bool) or ``payload`` is not bytes.
        ValueError: If ``channel`` is out of range, ``max_size`` is non-positive,
            or ``payload`` exceeds ``max_size``.
    """

    if isinstance(channel, bool) or not isinstance(channel, int):
        raise TypeError(f"TLV channel must be an integer, got {type(channel).__name__}.")

    if not (0 <= channel <= _MAX_CHANNEL_ID):
        raise ValueError(f"TLV channel must be between 0 and {_MAX_CHANNEL_ID}, got {channel}.")

    if not isinstance(payload, bytes):
        raise TypeError(f"TLV payload must be bytes, got {type(payload).__name__}.")

    if isinstance(max_size, bool) or not isinstance(max_size, int):
        raise TypeError(f"max_size must be an integer, got {type(max_size).__name__}.")

    if max_size <= 0:
        raise ValueError(f"max_size must be positive, got {max_size}.")

    if len(payload) > max_size:
        raise ValueError(f"TLV payload size ({len(payload)} bytes) exceeds maximum limit ({max_size} bytes).")

    header = struct.pack(TLV_HEADER_FORMAT, channel, len(payload))

    return header + payload


def unpack_tlv_header(
    header: bytes,
    /,
    *,
    max_size: int = config.MAX_TLV_FRAME_SIZE,
) -> tuple[int, int]:
    """Unpack and validate a 5-byte big-endian TLV frame header.

    Args:
        header: Exactly ``TLV_HEADER_SIZE`` bytes read from the wire.
        max_size: Maximum permitted payload byte length.

    Returns:
        Tuple of ``(channel_id, payload_length)``.

    Raises:
        ValueError: If ``header`` length is invalid, ``max_size`` is non-positive,
            or declared payload length exceeds ``max_size``.
    """

    if isinstance(max_size, bool) or not isinstance(max_size, int):
        raise TypeError(f"max_size must be an integer, got {type(max_size).__name__}.")

    if max_size <= 0:
        raise ValueError(f"max_size must be positive, got {max_size}.")

    if len(header) != TLV_HEADER_SIZE:
        raise ValueError(f"TLV header must be exactly {TLV_HEADER_SIZE} bytes, got {len(header)}.")

    channel, length = struct.unpack(TLV_HEADER_FORMAT, header)

    if length > max_size:
        raise ValueError(f"TLV frame length ({length} bytes) exceeds maximum limit ({max_size} bytes).")

    return int(channel), int(length)


def pack_length_prefixed(
    payload: bytes,
    /,
    *,
    max_size: int = config.MAX_TLV_FRAME_SIZE,
) -> bytes:
    """Prefix a payload with its 4-byte big-endian unsigned byte length.

    Args:
        payload: Raw payload bytes.
        max_size: Maximum permitted payload byte length.

    Returns:
        Length-prefixed bytes (4-byte header + payload).

    Raises:
        ValueError: If ``max_size`` is non-positive or ``payload`` exceeds ``max_size``.
    """

    if not isinstance(payload, bytes):
        raise TypeError(f"Length-prefixed payload must be bytes, got {type(payload).__name__}.")

    if isinstance(max_size, bool) or not isinstance(max_size, int):
        raise TypeError(f"max_size must be an integer, got {type(max_size).__name__}.")

    if max_size <= 0:
        raise ValueError(f"max_size must be positive, got {max_size}.")

    if len(payload) > max_size:
        raise ValueError(f"Length-prefixed payload ({len(payload)} bytes) exceeds maximum limit ({max_size} bytes).")

    return struct.pack(LENGTH_PREFIX_FORMAT, len(payload)) + payload


def format_ephemeral_delimiter(nonce: bytes | str, /) -> bytes:
    """Format a validated ephemeral EOF stream delimiter from a nonce token.

    Args:
        nonce: Non-empty ASCII nonce without null bytes or whitespace.

    Returns:
        Delimiter bytes formatted as ``b"__DECLUSOR_EOF_<nonce>__"``.

    Raises:
        TypeError: If ``nonce`` is neither ``bytes`` nor ``str``.
        ValueError: If ``nonce`` is empty, non-ASCII, or contains null bytes or whitespace.
    """

    if isinstance(nonce, str):
        try:
            nonce_bytes = nonce.encode("ascii")
        except UnicodeEncodeError as error:
            raise ValueError("Nonce must contain only ASCII characters.") from error
    elif isinstance(nonce, bytes):
        if any(byte > 127 for byte in nonce):
            raise ValueError("Nonce must contain only ASCII characters.")
        nonce_bytes = nonce
    else:
        raise TypeError(f"Nonce must be bytes or str, got {type(nonce).__name__}.")

    if not nonce_bytes:
        raise ValueError("Nonce cannot be empty.")

    validate_null_free(nonce_bytes, label="Nonce")

    if any(chr(byte).isspace() for byte in nonce_bytes):
        raise ValueError("Nonce cannot contain whitespace.")

    return EPHEMERAL_EOF_PREFIX + nonce_bytes + EPHEMERAL_EOF_SUFFIX


def validate_null_free(data: bytes, /, *, label: str = "Payload") -> bytes:
    """Ensure a byte sequence contains no null (``\\x00``) delimiter bytes.

    Args:
        data: Byte sequence to inspect.
        label: Human-readable field prefix used in error messages.

    Returns:
        The validated byte sequence unchanged.

    Raises:
        ValueError: If ``b"\\x00"`` appears anywhere in ``data``.
    """

    if b"\x00" in data:
        raise ValueError(f"{label} cannot contain null bytes.")

    return data
