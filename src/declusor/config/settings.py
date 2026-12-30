"""Framework constants, default parameters, and filesystem path configurations."""

from collections.abc import Callable
from pathlib import Path
from typing import Final

from .enums import CoreRoute, ExecutionMode, LauncherKind, LauncherOutputMode

PROJECT_NAME: Final[str] = "declusor"
"""Name of the project."""

PROJECT_DESCRIPTION: Final[str] = "A fast, modular, and extensible reverse-shell framework and payload delivery handler."
"""Short description of the project."""

CONTRACT_API_VERSION: Final[int] = 1
"""Current extension contract ABI version enforced during discovery and registration."""

IMPLANT_ENTRY_POINT_GROUP: Final[str] = "declusor.implants"
"""Standard Python entry point group name for external Declusor implant packages."""

TRANSPORT_ENTRY_POINT_GROUP: Final[str] = "declusor.transports"
"""Standard Python entry point group name for external Declusor transport packages."""


def _resolve_repo_root(module_file: Path | None = None, /) -> Path | None:
    """Return repository root when running from a source checkout, else None."""

    candidate = (module_file if module_file is not None else Path(__file__)).resolve().parents[3]
    has_markers = (
        (candidate / "pyproject.toml").is_file() and (candidate / "src" / "declusor" / "__init__.py").is_file() and (candidate / "plugins").is_dir()
    )

    return candidate if has_markers else None


def _resolve_optional_user_dir(home_resolver: Callable[[], Path] = Path.home, /) -> Path | None:
    """Resolve ``~/.declusor`` without failing at import time when HOME is unavailable."""

    try:
        return (home_resolver() / ".declusor").resolve()
    except (RuntimeError, OSError):
        return None


ROOT_DIR: Final[Path] = Path(__file__).resolve().parents[3]
"""Normalized root directory anchor relative to the package installation path."""

_REPO_ROOT: Final[Path | None] = _resolve_repo_root()

IMPLANTS_DIR: Final[Path | None] = (_REPO_ROOT / "plugins" / "implants").resolve() if _REPO_ROOT is not None else None
"""Repository-level implants directory when running from a source checkout, else None."""

TRANSPORTS_DIR: Final[Path | None] = (_REPO_ROOT / "plugins" / "transports").resolve() if _REPO_ROOT is not None else None
"""Repository-level transports directory when running from a source checkout, else None."""

_USER_DIR: Final[Path | None] = _resolve_optional_user_dir()

USER_IMPLANTS_DIR: Final[Path | None] = (_USER_DIR / "implants").resolve() if _USER_DIR is not None else None
"""Default user-level implants directory for drop-in extensions, or None if HOME is unavailable."""

USER_TRANSPORTS_DIR: Final[Path | None] = (_USER_DIR / "transports").resolve() if _USER_DIR is not None else None
"""Default user-level transports directory for drop-in extensions, or None if HOME is unavailable."""

MIN_PORT: Final[int] = 0
"""Minimum valid TCP port number (0 allows OS ephemeral port binding)."""

MAX_PORT: Final[int] = 65535
"""Maximum valid TCP port number."""

WILDCARD_BIND_HOSTS: Final[frozenset[str]] = frozenset({"0.0.0.0", "::", "0:0:0:0:0:0:0:0"})
"""Wildcard interface addresses valid for listener binding but not as remote connect targets."""

DEFAULT_BUFFER_SIZE: Final[int] = 4096
"""Default buffer size in bytes for network transport read operations."""

DEFAULT_TRANSPORT_FRAME_SIZE: Final[int] = 64 * 1024
"""Maximum payload chunk size in bytes per authenticated transport wire frame."""

DEFAULT_TCP_BACKLOG: Final[int] = 128
"""Default socket listen backlog queue depth."""

DEFAULT_CLIPBOARD_TIMEOUT_SECONDS: Final[float] = 5.0
"""Default timeout in seconds for system clipboard commands."""

DEFAULT_TASK_POOL_MAX_SIZE: Final[int] = 10
"""Default maximum number of worker threads registered in a TaskPool."""

DEFAULT_TASK_WAIT_TIMEOUT_SECONDS: Final[float] = 5.0
"""Default per-thread join timeout in seconds when draining a TaskPool."""

SHELL_SHUTDOWN_TIMEOUT_SECONDS: Final[float] = 2.0
"""Maximum seconds to wait for interactive shell output threads during teardown."""

DEFAULT_NONCE_BYTES: Final[int] = 16
"""Default number of random bytes generated for hexadecimal nonces."""

MAX_FILE_READ_BYTES: Final[int] = 64 * 1024 * 1024
"""Maximum file size in bytes permitted when loading local files into memory."""

DEFAULT_CONNECTION_TIMEOUT: Final[float | None] = None
"""Default connection timeout in seconds for network operations; None disables it."""

PREFERRED_DEFAULT_IMPLANT: Final[str] = "shell_socket"
"""Preferred default client implant identifier when available among discovered plugins."""

PREFERRED_DEFAULT_TRANSPORT: Final[str] = "tcp"
"""Preferred default transport identifier when available among discovered plugins."""

DEFAULT_EXECUTION_MODE: Final[ExecutionMode] = ExecutionMode.CLI
"""Default application execution mode."""

DEFAULT_LAUNCHER_OUTPUT_MODE: Final[LauncherOutputMode] = LauncherOutputMode.TERMINAL
"""Default client launcher output delivery mode."""

DEFAULT_LAUNCHER_KIND: Final[LauncherKind] = LauncherKind.STAGELESS
"""Default client launcher delivery strategy."""

PROTECTED_ROUTES: Final[frozenset[str]] = frozenset(route.value for route in CoreRoute)
"""Reserved application routes that cannot be overridden by implant commands."""

MAX_TLV_FRAME_SIZE: Final[int] = 96 * 1024 * 1024
"""Maximum payload size in bytes for a binary framed implant message (accommodates 64 MiB Base64)."""

DEFAULT_COMPLETION_BLOCKED_NAMES: Final[frozenset[str]] = frozenset(
    {
        "__pycache__",
        ".git",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        ".env",
        ".idea",
        ".vscode",
        ".tox",
        ".coverage",
        ".DS_Store",
    }
)
"""Common file and directory names ignored during interactive autocomplete."""

DEFAULT_COMPLETION_BLOCKED_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {
        ".pyc",
        ".pyo",
        ".pyd",
        ".swp",
        ".swo",
        ".bak",
        "~",
    }
)
"""Common file extensions ignored during interactive autocomplete."""
