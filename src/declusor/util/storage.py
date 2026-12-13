"""Filesystem validation and bounded binary file reading utilities."""

from pathlib import Path

from declusor import config


def load_file(filepath: str | Path, /, *, max_bytes: int = config.MAX_FILE_READ_BYTES) -> bytes:
    """Read a validated local file from the filesystem up to ``max_bytes``.

    Args:
        filepath: The path to the file to read.
        max_bytes: Maximum allowed file size in bytes.

    Returns:
        The content of the file as bytes.

    Raises:
        config.StorageValidationError: If the file does not exist, is not a file,
            exceeds ``max_bytes``, or cannot be read.
    """

    if max_bytes <= 0:
        raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

    resolved_path = ensure_file_exists(filepath)

    try:
        file_size = resolved_path.stat().st_size

        if file_size > max_bytes:
            raise config.StorageValidationError(
                f"file {resolved_path.name!r} size ({file_size} bytes) exceeds maximum limit ({max_bytes} bytes)",
                path=resolved_path,
            )

        with open(resolved_path, "rb") as file_handle:
            data = file_handle.read(max_bytes + 1)
    except OSError as error:
        raise config.StorageValidationError(f"could not read file {resolved_path!r}: {error}", path=resolved_path) from error

    if len(data) > max_bytes:
        raise config.StorageValidationError(
            f"file {resolved_path.name!r} exceeds maximum limit ({max_bytes} bytes)",
            path=resolved_path,
        )

    return data


def ensure_file_exists(filepath: str | Path, /) -> Path:
    """Ensure file existence and return its resolved canonical path.

    Args:
        filepath: The path to the file.

    Returns:
        The resolved file path.

    Raises:
        config.StorageValidationError: If the file does not exist, is not a file,
            is empty, or contains null bytes.
    """

    raw_path = str(filepath).strip()

    if not raw_path:
        raise config.StorageValidationError("File path cannot be empty.")

    if "\0" in raw_path:
        raise config.StorageValidationError("File path cannot contain null bytes.", path=filepath)

    resolved_path = Path(raw_path).resolve()

    if not resolved_path.exists():
        raise config.StorageValidationError(f"file {resolved_path.name!r} does not exist", path=resolved_path)

    if not resolved_path.is_file():
        raise config.StorageValidationError(f"{resolved_path.name!r} is not a file", path=resolved_path)

    return resolved_path
