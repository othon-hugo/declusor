"""Filesystem validation and bounded binary file reading and atomic writing utilities."""

import contextlib
import os
import tempfile
from pathlib import Path, PurePosixPath
from typing import Final

from declusor import config

_ATOMIC_TEMP_PREFIX: Final[str] = ".declusor_tmp_"
_INVALID_FILENAMES: Final[frozenset[str]] = frozenset({"", ".", ".."})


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


def extract_filename(path: str, /) -> str:
    """Extract the terminal filename component from a POSIX or Windows path string."""

    normalized = path.replace("\\", "/")

    return PurePosixPath(normalized).name


def resolve_destination_path(
    destination_path: Path | str | None,
    /,
    *,
    fallback_name: str,
    base_dir: Path | None = None,
) -> Path:
    """Resolve and validate a local destination file path against an optional base directory.

    When ``destination_path`` is ``None`` or points to an existing directory,
    ``fallback_name`` is used as the target filename.

    Raises:
        ValueError: If ``fallback_name`` is required and invalid (empty, ``.``, or ``..``).
        config.StorageValidationError: If the resolved parent directory does not exist.
    """

    if destination_path is None:
        if fallback_name in _INVALID_FILENAMES:
            raise ValueError("Cannot derive a valid local filename from source path.")

        anchor = base_dir if base_dir is not None else Path.cwd()
        candidate = anchor / fallback_name
    else:
        candidate = Path(str(destination_path).strip())

        if base_dir is not None and not candidate.is_absolute():
            candidate = base_dir / candidate

        if candidate.exists() and candidate.is_dir():
            if fallback_name in _INVALID_FILENAMES:
                raise ValueError("Cannot derive a valid local filename from source path.")

            candidate = candidate / fallback_name

    resolved = candidate.resolve()

    if not resolved.parent.exists() or not resolved.parent.is_dir():
        raise config.StorageValidationError(
            f"parent directory {str(resolved.parent)!r} does not exist",
            path=resolved,
        )

    return resolved


def save_file(filepath: str | Path, data: bytes, /, *, max_bytes: int = config.MAX_FILE_READ_BYTES) -> Path:
    """Atomically write bounded binary data to a validated local file path.

    Writes payload bytes into a sibling temporary file inside the target parent
    directory and replaces the destination atomically via ``os.replace``. Any
    failure removes the temporary file so partial writes are never left behind.

    Args:
        filepath: Destination local file path.
        data: Raw bytes to write.
        max_bytes: Maximum allowed payload size in bytes.

    Returns:
        The resolved destination ``Path``.

    Raises:
        ValueError: If ``max_bytes`` is not positive.
        config.StorageValidationError: If the path is invalid, parent directory does
            not exist, target is an existing directory, payload exceeds ``max_bytes``,
            or an OS I/O error occurs.
    """

    if max_bytes <= 0:
        raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

    raw_path = str(filepath).strip()

    if not raw_path:
        raise config.StorageValidationError("File path cannot be empty.")

    if "\0" in raw_path:
        raise config.StorageValidationError("File path cannot contain null bytes.", path=filepath)

    if len(data) > max_bytes:
        raise config.StorageValidationError(
            f"payload size ({len(data)} bytes) exceeds maximum limit ({max_bytes} bytes)",
            path=raw_path,
        )

    resolved_path = Path(raw_path).resolve()

    if resolved_path.exists() and resolved_path.is_dir():
        raise config.StorageValidationError(f"{resolved_path.name!r} is a directory", path=resolved_path)

    parent_dir = resolved_path.parent

    if not parent_dir.exists() or not parent_dir.is_dir():
        raise config.StorageValidationError(
            f"parent directory {str(parent_dir)!r} does not exist",
            path=resolved_path,
        )

    temp_path: Path | None = None
    committed = False

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=parent_dir,
            prefix=_ATOMIC_TEMP_PREFIX,
            delete=False,
        ) as temp_handle:
            temp_path = Path(temp_handle.name)
            temp_handle.write(data)
            temp_handle.flush()

        os.replace(temp_path, resolved_path)
        committed = True
    except OSError as error:
        raise config.StorageValidationError(f"could not write file {resolved_path!r}: {error}", path=resolved_path) from error
    finally:
        if not committed and temp_path is not None:
            with contextlib.suppress(OSError):
                os.unlink(temp_path)

    return resolved_path
