"""Filesystem validation and bounded binary/text file reading and atomic writing utilities."""

import contextlib
import os
import tempfile
from pathlib import Path, PurePosixPath
from typing import Final

from declusor import config

from .security import _has_control_chars, validate_safe_path_string

__all__ = [
    "ensure_file_exists",
    "extract_filename",
    "load_file",
    "load_text_file",
    "resolve_destination_path",
    "resolve_source_path",
    "save_file",
]

_ATOMIC_TEMP_PREFIX: Final[str] = ".declusor_tmp_"
_INVALID_FILENAMES: Final[frozenset[str]] = frozenset({"", ".", ".."})


def load_file(filepath: str | Path, /, *, max_bytes: int = config.MAX_FILE_READ_BYTES) -> bytes:
    """Read a validated local file from the filesystem up to ``max_bytes``.

    Args:
        filepath: Path to the file to read.
        max_bytes: Maximum allowed file size in bytes.

    Returns:
        The content of the file as bytes.

    Raises:
        ValueError: If ``max_bytes`` is not positive.
        config.StorageValidationError: If the file does not exist, is not a file,
            exceeds ``max_bytes``, or cannot be read.
    """

    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
        raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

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


def load_text_file(
    filepath: str | Path,
    /,
    *,
    max_bytes: int = config.MAX_FILE_READ_BYTES,
    encoding: str = "utf-8",
) -> str:
    """Read a bounded local file and decode it as text.

    Args:
        filepath: Path to the text file to read.
        max_bytes: Maximum allowed file size in bytes.
        encoding: Text encoding used to decode the file contents.

    Returns:
        Decoded file contents.

    Raises:
        ValueError: If ``max_bytes`` is not positive.
        config.StorageValidationError: If reading or decoding fails.
    """

    data = load_file(filepath, max_bytes=max_bytes)

    try:
        return data.decode(encoding)
    except UnicodeDecodeError as error:
        raise config.StorageValidationError(
            f"could not decode file {filepath!r} as {encoding}: {error}",
            path=filepath,
        ) from error


def ensure_file_exists(filepath: str | Path, /) -> Path:
    """Ensure file existence and return its resolved canonical path.

    Args:
        filepath: The path to the file.

    Returns:
        The resolved file path.

    Raises:
        config.StorageValidationError: If the path is invalid, does not exist,
            is not a regular file, or cannot be inspected.
    """

    cleaned = _sanitize_storage_path(filepath)

    try:
        resolved_path = _expand_user_path(cleaned).resolve()

        if not resolved_path.exists():
            raise config.StorageValidationError(f"file {resolved_path.name!r} does not exist", path=resolved_path)

        if not resolved_path.is_file():
            raise config.StorageValidationError(f"{resolved_path.name!r} is not a file", path=resolved_path)
    except config.StorageValidationError:
        raise
    except (OSError, ValueError) as error:
        raise config.StorageValidationError(f"invalid file path {cleaned!r}: {error}", path=cleaned) from error

    return resolved_path


def resolve_source_path(source_path: str | Path, /, *, base_dir: Path | None = None) -> Path:
    """Sanitize, anchor, and verify that a local source file exists.

    Args:
        source_path: Raw local source path string or ``Path``.
        base_dir: Optional directory used to resolve relative paths.

    Returns:
        Canonical resolved ``Path`` to an existing file.

    Raises:
        config.StorageValidationError: If the path is invalid, missing, or not a file.
    """

    cleaned = _sanitize_storage_path(source_path)
    candidate = _expand_user_path(cleaned)

    if base_dir is not None and not candidate.is_absolute():
        candidate = _expand_user_path(base_dir) / candidate

    return ensure_file_exists(candidate)


def extract_filename(path: str, /) -> str:
    """Extract the terminal filename component from a POSIX or Windows path string.

    Args:
        path: POSIX or Windows path string.

    Returns:
        Final path component name, or empty string if none exists.
    """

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

    Args:
        destination_path: Optional target file or directory path.
        fallback_name: Filename appended when ``destination_path`` is ``None`` or a directory.
        base_dir: Optional anchor directory for relative paths.

    Returns:
        Canonical resolved destination file ``Path``.

    Raises:
        ValueError: If ``fallback_name`` is required and invalid (empty, ``.``, or ``..``).
        config.StorageValidationError: If the path is invalid, parent directory is missing,
            or final target resolves to an existing directory.
    """

    if destination_path is None:
        _validate_fallback_filename(fallback_name)

        anchor = _expand_user_path(base_dir) if base_dir is not None else Path.cwd()
        candidate = anchor / fallback_name
    else:
        cleaned = _sanitize_storage_path(destination_path)
        candidate = _expand_user_path(cleaned)

        if base_dir is not None and not candidate.is_absolute():
            candidate = _expand_user_path(base_dir) / candidate

        try:
            if candidate.is_symlink():
                raise config.StorageValidationError(f"Destination path {candidate!r} cannot be a symlink.", path=candidate)

            is_existing_dir = candidate.exists() and candidate.is_dir()
        except config.StorageValidationError:
            raise
        except (OSError, ValueError) as error:
            raise config.StorageValidationError(f"invalid destination path {cleaned!r}: {error}", path=cleaned) from error

        if is_existing_dir:
            _validate_fallback_filename(fallback_name)

            candidate = candidate / fallback_name
        elif _has_trailing_separator(cleaned):
            raise config.StorageValidationError(f"Destination directory {cleaned!r} does not exist.", path=candidate)

    try:
        return _resolve_non_symlink_destination(candidate, create_parents=False)
    except config.StorageValidationError:
        raise
    except (OSError, ValueError) as error:
        raise config.StorageValidationError(f"invalid destination path {candidate!r}: {error}", path=candidate) from error


def save_file(
    filepath: str | Path,
    data: bytes,
    /,
    *,
    max_bytes: int = config.MAX_FILE_READ_BYTES,
    create_parents: bool = False,
) -> Path:
    """Atomically write bounded binary data to a validated local file path.

    Writes payload bytes into a sibling temporary file inside the target parent
    directory and replaces the destination atomically via ``os.replace``. Any
    failure removes the temporary file so partial writes are never left behind.

    Args:
        filepath: Destination local file path.
        data: Raw bytes to write.
        max_bytes: Maximum allowed payload size in bytes.
        create_parents: When True, create missing parent directories before writing.

    Returns:
        The resolved destination ``Path``.

    Raises:
        ValueError: If ``max_bytes`` is not positive.
        config.StorageValidationError: If the path is invalid, parent directory does
            not exist (when ``create_parents`` is False), target is an existing directory,
            payload exceeds ``max_bytes``, or an OS I/O error occurs.
    """

    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
        raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

    if max_bytes <= 0:
        raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

    cleaned = _sanitize_storage_path(filepath)

    if _has_trailing_separator(cleaned):
        raise config.StorageValidationError(f"Destination path {cleaned!r} is a directory.", path=cleaned)

    if len(data) > max_bytes:
        raise config.StorageValidationError(
            f"payload size ({len(data)} bytes) exceeds maximum limit ({max_bytes} bytes)",
            path=cleaned,
        )

    resolved_path = _prepare_destination_path(cleaned, create_parents=create_parents)
    _write_bytes_atomically(resolved_path, data)

    return resolved_path


def _prepare_destination_path(cleaned: str, /, *, create_parents: bool) -> Path:
    """Resolve destination path, rejecting symlinks and directories and ensuring parent exists."""

    try:
        return _resolve_non_symlink_destination(_expand_user_path(cleaned), create_parents=create_parents)
    except config.StorageValidationError:
        raise
    except (OSError, ValueError) as error:
        raise config.StorageValidationError(f"could not prepare destination {cleaned!r}: {error}", path=cleaned) from error


def _expand_user_path(path_value: str | Path, /) -> Path:
    """Expand leading '~' user home prefixes, translating RuntimeError to StorageValidationError."""

    try:
        return Path(path_value).expanduser()
    except RuntimeError as error:
        raise config.StorageValidationError(f"could not resolve home directory for {str(path_value)!r}: {error}", path=path_value) from error


def _has_trailing_separator(raw_path: str, /) -> bool:
    """Return True when ``raw_path`` ends with a POSIX or OS path separator."""

    return raw_path.endswith("/") or raw_path.endswith(os.sep) or (os.altsep is not None and raw_path.endswith(os.altsep))


def _resolve_non_symlink_destination(candidate: Path, *, create_parents: bool = False) -> Path:
    """Validate destination path without following terminal symlinks or creating orphan parents."""

    if candidate.is_symlink():
        raise config.StorageValidationError(f"Destination path {candidate!r} cannot be a symlink.", path=candidate)

    if candidate.exists() and candidate.is_dir():
        resolved_dir = candidate.resolve()
        raise config.StorageValidationError(f"{resolved_dir.name!r} is a directory", path=resolved_dir)

    if candidate.name in _INVALID_FILENAMES:
        raise config.StorageValidationError(f"Destination path {str(candidate)!r} is not a valid file path.", path=candidate)

    resolved_parent = candidate.parent.resolve()
    resolved_target = resolved_parent / candidate.name

    if resolved_target.is_symlink():
        raise config.StorageValidationError(f"Destination path {resolved_target!r} cannot be a symlink.", path=resolved_target)

    if resolved_target.exists() and resolved_target.is_dir():
        raise config.StorageValidationError(f"{resolved_target.name!r} is a directory", path=resolved_target)

    if create_parents:
        resolved_parent.mkdir(parents=True, exist_ok=True)
    elif not resolved_parent.exists() or not resolved_parent.is_dir():
        raise config.StorageValidationError(
            f"parent directory {str(resolved_parent)!r} does not exist",
            path=resolved_target,
        )

    return resolved_target


def _write_bytes_atomically(resolved_path: Path, data: bytes, /) -> None:
    """Write ``data`` to a sibling temp file and atomically replace ``resolved_path``."""

    temp_path: Path | None = None
    committed = False

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=resolved_path.parent,
            prefix=_ATOMIC_TEMP_PREFIX,
            delete=False,
        ) as temp_handle:
            temp_path = Path(temp_handle.name)
            temp_handle.write(data)
            temp_handle.flush()

        if resolved_path.is_symlink():
            raise OSError(f"Refusing to write through symlink: {resolved_path}")

        os.replace(temp_path, resolved_path)
        committed = True
    except OSError as error:
        raise config.StorageValidationError(f"could not write file {resolved_path!r}: {error}", path=resolved_path) from error
    finally:
        if not committed and temp_path is not None:
            with contextlib.suppress(OSError):
                os.unlink(temp_path)


def _validate_fallback_filename(fallback_name: str, /) -> None:
    """Validate that a derived fallback filename contains no path separators or control characters."""

    if (
        fallback_name in _INVALID_FILENAMES
        or "/" in fallback_name
        or "\\" in fallback_name
        or "\x00" in fallback_name
        or _has_control_chars(fallback_name)
    ):
        raise ValueError("Cannot derive a valid local filename from source path.")


def _sanitize_storage_path(filepath: str | Path) -> str:
    """Validate a raw path object or string and raise StorageValidationError on violation."""

    if not isinstance(filepath, (str, os.PathLike)):
        raise config.StorageValidationError(
            f"File path must be a string or PathLike, got {type(filepath).__name__}.",
            path=None,
        )

    raw_text = os.fspath(filepath)

    if not isinstance(raw_text, str):
        raise config.StorageValidationError(
            f"File path must be a string or PathLike, got {type(raw_text).__name__}.",
            path=None,
        )

    try:
        return validate_safe_path_string(raw_text, label="File path")
    except (TypeError, ValueError) as error:
        raise config.StorageValidationError(str(error), path=filepath if raw_text.strip() else None) from error
