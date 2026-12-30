"""Security validation guards, network validators, HMAC helpers, and CSPRNG token utilities."""

import hashlib
import hmac
import ipaddress
import math
import re
import secrets
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from declusor import config

__all__ = [
    "compute_hmac_sha256",
    "constant_time_equals",
    "generate_nonce",
    "sanitize_terminal_stream",
    "sanitize_terminal_text",
    "validate_file_extension",
    "validate_file_relative",
    "validate_host",
    "validate_non_empty_key",
    "validate_non_empty_string",
    "validate_port",
    "validate_safe_path_string",
    "validate_timeout",
]

_ASCII_CONTROL_CHAR_LIMIT: Final[int] = 32
_ASCII_DEL_CHAR: Final[int] = 0x7F
_C1_CONTROL_CHAR_LIMIT: Final[int] = 0x9F
_FORBIDDEN_HOST_CHARS: Final[frozenset[str]] = frozenset("\"'$`\\;/&|<>(){}/![]")
_TERMINAL_ESCAPE_TEXT_RE: Final[re.Pattern[str]] = re.compile(
    r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)?|[PX^_][^\x1b]*(?:\x1b\\)?|\[[0-?]*[ -/]*[@-~]|.)"
    r"|\x9d[^\x07\x9c]*(?:\x07|\x9c)?"
    r"|[\x90\x98\x9e\x9f][^\x9c]*(?:\x9c)?"
    r"|\x9b[0-?]*[ -/]*[@-~]"
)
_TERMINAL_STREAM_UNSAFE_RE: Final[re.Pattern[bytes]] = re.compile(
    rb"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)?|[PX^_][^\x1b]*(?:\x1b\\)?|\[[0-?]*[ -/]*[@-~]|.)"
    rb"|\x1b$"
    rb"|\xc2\x9d(?:[^\x07\xc2]|\xc2(?!\x9c))*(?:\x07|\xc2\x9c)?"
    rb"|\xc2[\x90\x98\x9e\x9f](?:[^\xc2]|\xc2(?!\x9c))*(?:\xc2\x9c)?"
    rb"|\xc2\x9b[0-?]*[ -/]*[@-~]"
    rb"|\xc2[\x80-\x9f]"
    rb"|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)
_SGR_SEQUENCE_BYTES_RE: Final[re.Pattern[bytes]] = re.compile(rb"\x1b\[[0-9;]*m")


def _has_control_chars(text: str, /) -> bool:
    """Return True when ``text`` contains ASCII C0, DEL, or Unicode C1 control characters."""

    return any(ord(char) < _ASCII_CONTROL_CHAR_LIMIT or _ASCII_DEL_CHAR <= ord(char) <= _C1_CONTROL_CHAR_LIMIT for char in text)


def _has_non_c0_control_chars(text: str, /) -> bool:
    """Return True when ``text`` contains DEL (0x7F) or Unicode C1 control characters (0x80-0x9F)."""

    return any(_ASCII_DEL_CHAR <= ord(char) <= _C1_CONTROL_CHAR_LIMIT for char in text)


def sanitize_terminal_text(text: str, /) -> str:
    """Strip ANSI/OSC/DCS/CSI escape sequences and control characters from untrusted text.

    Prevents untrusted remote errors or metadata from injecting terminal escape
    sequences (such as OSC-52 clipboard writes) into operator consoles.

    Args:
        text: Raw untrusted text string.

    Returns:
        Text with escape sequences and control characters removed.
    """

    without_sequences = _TERMINAL_ESCAPE_TEXT_RE.sub("", text)

    return "".join(
        char for char in without_sequences if not (ord(char) < _ASCII_CONTROL_CHAR_LIMIT or _ASCII_DEL_CHAR <= ord(char) <= _C1_CONTROL_CHAR_LIMIT)
    )


def sanitize_terminal_stream(data: bytes, /) -> bytes:
    """Strip dangerous terminal escape and control bytes while preserving SGR colors and UTF-8.

    Removes 7-bit OSC/DCS/SOS/PM/APC sequences, non-SGR CSI sequences, dangling
    ESC bytes, UTF-8 encoded C1 controls (``0xC2 0x80..0x9F``), and C0/DEL control
    bytes except tab, LF, and CR. Valid multi-byte UTF-8 continuation bytes are
    preserved untouched.

    Args:
        data: Raw byte chunk streamed from a remote session.

    Returns:
        Sanitized byte chunk safe to display on an operator terminal.
    """

    if not data:
        return b""

    def _replace(match: re.Match[bytes]) -> bytes:
        token = match.group(0)

        if _SGR_SEQUENCE_BYTES_RE.fullmatch(token):
            return token

        return b""

    return _TERMINAL_STREAM_UNSAFE_RE.sub(_replace, data)


def validate_non_empty_string(value: str, /, *, label: str = "Value") -> str:
    """Validate that a value is a string containing non-whitespace characters.

    Args:
        value: Input string to validate.
        label: Human-readable field prefix used in error messages.

    Returns:
        Stripped non-empty string.

    Raises:
        TypeError: If ``value`` is not a ``str``.
        ValueError: If ``value`` is empty or contains only whitespace.
    """

    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string, got {type(value).__name__}.")

    cleaned = value.strip()

    if not cleaned:
        raise ValueError(f"{label} cannot be empty.")

    return cleaned


def validate_safe_path_string(raw_path: str, /, *, label: str = "Path") -> str:
    """Validate that a path string is non-empty and free of null bytes or ASCII control characters.

    Args:
        raw_path: Raw path string to sanitize and validate.
        label: Human-readable field prefix used in error messages.

    Returns:
        Stripped validated path string.

    Raises:
        TypeError: If ``raw_path`` is not a ``str``.
        ValueError: If the path is empty, contains null bytes, or contains ASCII control characters.
    """

    cleaned = validate_non_empty_string(raw_path, label=label)

    if "\0" in cleaned:
        raise ValueError(f"{label} cannot contain null bytes.")

    if _has_control_chars(cleaned) or _has_non_c0_control_chars(raw_path):
        raise ValueError(f"{label} cannot contain control characters or newlines.")

    return cleaned


def validate_host(host: str, /, *, label: str = "Host") -> str:
    """Validate a hostname or IP literal against emptiness and injection metacharacters.

    Args:
        host: Hostname, IPv4, or IPv6 literal string.
        label: Human-readable field prefix used in error messages.

    Returns:
        Stripped validated host string.

    Raises:
        TypeError: If ``host`` is not a ``str``.
        ValueError: If ``host`` is empty, contains whitespace, control characters,
            or shell/Python quote and command metacharacters.
    """

    cleaned = validate_non_empty_string(host, label=label)

    if any(char.isspace() for char in cleaned) or _has_control_chars(cleaned) or _has_non_c0_control_chars(host):
        raise ValueError(f"{label} cannot contain whitespace or control characters.")

    if any(char in _FORBIDDEN_HOST_CHARS for char in cleaned):
        raise ValueError(f"{label} contains forbidden characters.")

    if cleaned.startswith("-"):
        raise ValueError(f"{label} cannot start with '-'.")

    if ".." in cleaned:
        raise ValueError(f"{label} cannot contain consecutive dots.")

    if ":" in cleaned:
        try:
            ipaddress.ip_address(cleaned)
        except ValueError as error:
            raise ValueError(f"{label} is not a valid IPv6 literal: {cleaned!r}.") from error

    return cleaned


def validate_port(port: int, /, *, label: str = "Port") -> int:
    """Validate a TCP/UDP port integer within ``config.MIN_PORT..config.MAX_PORT``.

    Args:
        port: Port number to validate.
        label: Human-readable field prefix used in error messages.

    Returns:
        Validated port integer.

    Raises:
        TypeError: If ``port`` is not an ``int`` or is a ``bool``.
        ValueError: If ``port`` falls outside ``[MIN_PORT, MAX_PORT]``.
    """

    if isinstance(port, bool) or not isinstance(port, int):
        raise TypeError(f"{label} must be an integer, got {type(port).__name__}.")

    if not (config.MIN_PORT <= port <= config.MAX_PORT):
        raise ValueError(f"{label} must be between {config.MIN_PORT} and {config.MAX_PORT}, got {port}.")

    return port


def validate_timeout(
    timeout: float,
    /,
    *,
    allow_zero: bool = False,
    label: str = "Timeout",
) -> float:
    """Validate a finite numeric timeout value.

    Args:
        timeout: Timeout duration in seconds.
        allow_zero: Whether ``0.0`` (non-blocking) is accepted.
        label: Human-readable field prefix used in error messages.

    Returns:
        Validated timeout as ``float``.

    Raises:
        TypeError: If ``timeout`` is a ``bool`` or not numeric.
        ValueError: If ``timeout`` is NaN, infinite, negative, or zero when disallowed.
    """

    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise TypeError(f"{label} must be a finite number, got {type(timeout).__name__}.")

    value = float(timeout)

    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite, got {timeout!r}.")

    if allow_zero:
        if value < 0:
            raise ValueError(f"{label} must be non-negative, got {timeout}.")
    elif value <= 0:
        raise ValueError(f"{label} must be positive, got {timeout}.")

    return value


def validate_non_empty_key(key: str | bytes, /, *, label: str = "Key") -> bytes:
    """Encode and validate that a cryptographic or obfuscation key is non-empty.

    Args:
        key: Key material as ``str`` (UTF-8 encoded) or ``bytes``.
        label: Human-readable field prefix used in error messages.

    Returns:
        Non-empty key bytes.

    Raises:
        TypeError: If ``key`` is neither ``str`` nor ``bytes``.
        ValueError: If the resulting key byte sequence is empty.
    """

    if isinstance(key, str):
        key_bytes = key.encode("utf-8")
    elif isinstance(key, bytes):
        key_bytes = key
    else:
        raise TypeError(f"{label} must be str or bytes, got {type(key).__name__}.")

    if not key_bytes:
        raise ValueError(f"{label} cannot be empty.")

    return key_bytes


def compute_hmac_sha256(key: bytes, *parts: bytes) -> bytes:
    """Compute an HMAC-SHA256 digest over one or more ordered byte segments.

    Args:
        key: Non-empty secret key bytes.
        *parts: Ordered byte segments fed into the MAC.

    Returns:
        32-byte HMAC-SHA256 digest.

    Raises:
        ValueError: If ``key`` is empty.
    """

    if not key:
        raise ValueError("HMAC key cannot be empty.")

    mac = hmac.new(key, digestmod=hashlib.sha256)

    for part in parts:
        mac.update(part)

    return mac.digest()


def constant_time_equals(left: bytes, right: bytes, /) -> bool:
    """Compare two byte sequences in constant time to prevent timing side-channels.

    Args:
        left: First byte sequence.
        right: Second byte sequence.

    Returns:
        True when both sequences are equal, False otherwise.
    """

    return hmac.compare_digest(left, right)


def validate_file_extension(file: str | Path, allowed_extensions: Iterable[str]) -> bool:
    """Check if a file extension is in the set of allowed extensions.

    Args:
        file: The file path or name to check.
        allowed_extensions: An iterable of allowed extension strings (e.g., ['.txt', '.py']).

    Returns:
        True if the file extension is allowed, False otherwise.
    """

    file = Path(file)
    file_extension = file.suffix

    allowed_extensions = {ext.casefold() for ext in allowed_extensions}

    return file_extension.casefold() in allowed_extensions


def validate_file_relative(filepath: str | Path, base_dir: str | Path) -> bool:
    """Check if a file path is relative to a given base directory.

    Args:
        filepath: The file path to check.
        base_dir: The base directory path.

    Returns:
        True if the file path is relative to the base directory, False otherwise.
    """

    filepath = Path(filepath).resolve()
    base_dir = Path(base_dir).resolve()

    return filepath.is_relative_to(base_dir)


def generate_nonce(nbytes: int = config.DEFAULT_NONCE_BYTES) -> str:
    """Generate a cryptographically secure hexadecimal nonce token.

    Args:
        nbytes: Positive number of random bytes to generate (default: 16,
            producing a 32-character hex string).

    Returns:
        Hexadecimal string token.

    Raises:
        TypeError: If ``nbytes`` is a ``bool`` or not an integer.
        ValueError: If ``nbytes`` is not positive.
    """

    if isinstance(nbytes, bool) or not isinstance(nbytes, int):
        raise TypeError(f"nbytes must be an integer, got {type(nbytes).__name__}.")

    if nbytes <= 0:
        raise ValueError(f"nbytes must be positive, got {nbytes}.")

    return secrets.token_hex(nbytes)
