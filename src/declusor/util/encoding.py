"""Encoding, hashing, shell argument quoting, and string template formatting utilities."""

from base64 import b64decode, b64encode
from hashlib import sha256
from string import Template
from typing import Final

__all__ = [
    "convert_base64_to_bytes",
    "convert_to_base64",
    "convert_to_bytes",
    "decode_hex_bytes",
    "encoded_base64_length",
    "format_template",
    "hash_sha256",
    "quote",
    "render_shell_wrapper",
    "xor_bytes",
]

_BASE64_INPUT_BLOCK: Final[int] = 3
_BASE64_OUTPUT_BLOCK: Final[int] = 4


def quote(s: str) -> str:
    """Safely quote and escape a string as a single-quoted token.

    Wraps the string in single quotes with embedded single quotes safely
    escaped, guaranteeing that the result is always a quoted token safe for
    both shell argument interpolation and Python string literal evaluation.

    Args:
        s: The string to quote.

    Returns:
        A single-quoted escaped version of the input string.
    """

    return "'" + s.replace("'", "'\"'\"'") + "'"


def format_template(template_str: str, /, **kwargs: str | int) -> str:
    """Substitute placeholders in a ``$``-based template string.

    Uses ``string.Template.safe_substitute``, so placeholders without a
    matching keyword argument are left unchanged rather than raising an error.

    Args:
        template_str: The template containing ``$KEY`` or ``${KEY}`` placeholders.
        **kwargs: Key-value pairs to substitute into the template.

    Returns:
        The template string with all matched placeholders replaced.
    """

    return Template(template_str).safe_substitute(**kwargs)


def render_shell_wrapper(
    payload: str,
    wrapper_template: str,
    /,
    *,
    placeholder: str = "$DECLUSOR_SCRIPT",
) -> str:
    """Inject a script payload into a launcher wrapper template.

    Args:
        payload: Rendered script payload string.
        wrapper_template: Wrapper template containing ``placeholder``.
        placeholder: Variable placeholder name (default ``"$DECLUSOR_SCRIPT"``).

    Returns:
        Wrapped launcher command string.
    """

    key = placeholder.removeprefix("$").strip("{}")

    return format_template(wrapper_template, **{key: payload})


def convert_to_bytes(data: bytes | str, /) -> bytes:
    """Convert a string to UTF-8 bytes, or return bytes unchanged.

    Args:
        data: The string or bytes object to convert.

    Returns:
        The bytes representation of the input.
    """

    return data.encode() if isinstance(data, str) else data


def decode_hex_bytes(data: str | bytes, /) -> bytes:
    """Decode an ASCII hexadecimal string or bytes sequence back into raw bytes.

    Args:
        data: Hexadecimal string or ASCII-encoded hex bytes.

    Returns:
        Decoded raw byte payload.

    Raises:
        ValueError: If ``data`` contains non-ASCII bytes or invalid hexadecimal characters.
    """

    try:
        hex_text = data.decode("ascii") if isinstance(data, bytes) else data
    except UnicodeDecodeError as error:
        raise ValueError(f"Hex payload must be valid ASCII: {error}") from error

    return bytes.fromhex(hex_text)


def convert_to_base64(data: str | bytes, /) -> str:
    """Convert a string or bytes payload to its Base64 encoded representation.

    Args:
        data: The string or bytes object to convert.

    Returns:
        The Base64 encoded string.
    """

    return b64encode(convert_to_bytes(data)).decode()


def convert_base64_to_bytes(data: str, /, *, validate: bool = False) -> bytes:
    """Convert a Base64 encoded string back to its original bytes representation.

    Args:
        data: The Base64 encoded string to convert.
        validate: When True, reject non-Base64 characters strictly.

    Returns:
        The original bytes representation.

    Raises:
        binascii.Error: If ``data`` is malformed or (when ``validate=True``) contains
            non-Base64 characters.
    """

    return b64decode(data, validate=validate)


def encoded_base64_length(decoded_bytes: int, /) -> int:
    """Compute the exact Base64-encoded ASCII length for a payload of ``decoded_bytes``.

    Args:
        decoded_bytes: Non-negative raw payload size in bytes.

    Returns:
        Number of ASCII characters in the Base64 representation.

    Raises:
        ValueError: If ``decoded_bytes`` is negative.
    """

    if decoded_bytes < 0:
        raise ValueError(f"decoded_bytes must be non-negative, got {decoded_bytes}.")

    blocks = (decoded_bytes + _BASE64_INPUT_BLOCK - 1) // _BASE64_INPUT_BLOCK

    return blocks * _BASE64_OUTPUT_BLOCK


def hash_sha256(data: str | bytes, /) -> bytes:
    """Hash a string or bytes payload using SHA-256.

    Args:
        data: The string or bytes object to hash.

    Returns:
        The SHA-256 digest as bytes.
    """

    return sha256(convert_to_bytes(data)).digest()


def xor_bytes(data: bytes, key: bytes, offset: int = 0) -> bytes:
    """Apply repeating-key XOR cipher to data starting from a keystream offset.

    Symmetric operation: encrypting and decrypting use identical logic.
    Supporting an offset allows stream ciphers across fragmented TCP packets
    to remain synchronized without key reset.

    Args:
        data: Raw bytes to encrypt or decrypt.
        key: Non-empty encryption key.
        offset: Non-negative starting index in the repeating keystream.

    Returns:
        The XOR-transformed bytes.

    Raises:
        ValueError: If key is empty or offset is negative.
    """

    if not key:
        raise ValueError("XOR key cannot be empty.")

    if offset < 0:
        raise ValueError("Offset cannot be negative.")

    if not data:
        return b""

    key_len = len(key)

    return bytes(b ^ key[(offset + i) % key_len] for i, b in enumerate(data))
