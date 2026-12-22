"""Framework constants, default parameters, and filesystem path configurations."""

from pathlib import Path
from typing import Final

from .enums import CoreRoute, DeclusorImplants, DeclusorTransports, ExecutionMode, LauncherKind, LauncherOutputMode

PROJECT_NAME: Final[str] = "declusor"
"""Name of the project."""

PROJECT_DESCRIPTION: Final[str] = "A fast, modular, and extensible reverse-shell framework and payload delivery handler."
"""Short description of the project."""

IMPLANT_ENTRY_POINT_GROUP: Final[str] = "declusor.implants"
"""Standard Python entry point group name for external Declusor implant packages."""

TRANSPORT_ENTRY_POINT_GROUP: Final[str] = "declusor.transports"
"""Standard Python entry point group name for external Declusor transport packages."""

ROOT_DIR: Final[Path] = Path(__file__).resolve().parents[3]
"""Normalized root directory of the project."""

IMPLANTS_DIR: Final[Path] = (ROOT_DIR / "plugins" / "implants").resolve()
"""Root implants directory for built-in and repository-level implants."""

TRANSPORTS_DIR: Final[Path] = (ROOT_DIR / "plugins" / "transports").resolve()
"""Root transports directory for built-in and repository-level transports."""

_USER_DIR: Final[Path] = (Path.home() / ".declusor").resolve()

USER_IMPLANTS_DIR: Final[Path] = (_USER_DIR / "implants").resolve()
"""Default user-level implants directory for drop-in extensions."""

USER_TRANSPORTS_DIR: Final[Path] = (_USER_DIR / "transports").resolve()
"""Default user-level transports directory for drop-in extensions."""

MIN_PORT: Final[int] = 0
"""Minimum valid TCP port number (0 allows OS ephemeral port binding)."""

MAX_PORT: Final[int] = 65535
"""Maximum valid TCP port number."""

DEFAULT_BUFFER_SIZE: Final[int] = 4096
"""Default buffer size in bytes for network transport read operations."""

DEFAULT_TCP_BACKLOG: Final[int] = 128
"""Default socket listen backlog queue depth."""

DEFAULT_CLIENT_ACK_SEED: Final[bytes] = b"declusor"
"""Default client acknowledgment seed used for SHA-256 calculation."""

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

DEFAULT_DECLUSOR_IMPLANT: Final[DeclusorImplants] = DeclusorImplants.SHELL_SOCKET
"""Default client implant identifier."""

DEFAULT_DECLUSOR_TRANSPORT: Final[DeclusorTransports] = DeclusorTransports.TCP
"""Default transport identifier for accepted client connections."""

DEFAULT_EXECUTION_MODE: Final[ExecutionMode] = ExecutionMode.CLI
"""Default application execution mode."""

DEFAULT_LAUNCHER_OUTPUT_MODE: Final[LauncherOutputMode] = LauncherOutputMode.TERMINAL
"""Default client launcher output delivery mode."""

DEFAULT_LAUNCHER_KIND: Final[LauncherKind] = LauncherKind.STAGED
"""Default client launcher delivery strategy."""

PROTECTED_ROUTES: Final[frozenset[str]] = frozenset(route.value for route in CoreRoute)
"""Reserved application routes that cannot be overridden by implant commands."""

DEFAULT_XOR_KEY: Final[bytes] = b"declusor"
"""Default obfuscation key for XOR transport."""

DEFAULT_HMAC_KEY: Final[bytes] = b"declusor"
"""Default pre-shared authentication key for HMAC transport."""

MAX_TLV_FRAME_SIZE: Final[int] = 64 * 1024 * 1024
"""Maximum payload size in bytes for a binary framed transport or implant message."""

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
