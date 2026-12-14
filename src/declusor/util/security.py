"""Security validation guards, path traversal checks, and CSPRNG token utilities."""

import secrets
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from declusor import config

_ASCII_CONTROL_CHAR_LIMIT: Final[int] = 32


def validate_safe_path_string(raw_path: str, /, *, label: str = "Path") -> str:
    """Validate that a path string is non-empty and free of null bytes or ASCII control characters.

    Args:
        raw_path: Raw path string to sanitize and validate.
        label: Human-readable field prefix used in error messages.

    Returns:
        Stripped validated path string.

    Raises:
        ValueError: If the path is empty, contains null bytes, or contains ASCII control characters.
    """

    cleaned = raw_path.strip()

    if not cleaned:
        raise ValueError(f"{label} cannot be empty.")

    if "\0" in cleaned:
        raise ValueError(f"{label} cannot contain null bytes.")

    if any(ord(char) < _ASCII_CONTROL_CHAR_LIMIT for char in cleaned):
        raise ValueError(f"{label} cannot contain control characters or newlines.")

    return cleaned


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
        ValueError: If ``nbytes`` is not positive.
    """

    if nbytes <= 0:
        raise ValueError(f"nbytes must be positive, got {nbytes}.")

    return secrets.token_hex(nbytes)
