"""Centralized domain enumerations for Declusor."""

from enum import IntEnum, StrEnum


class DeclusorImplants(StrEnum):
    """Canonical built-in implant identifiers."""

    SHELL_SOCKET = "shell_socket"
    """POSIX shell client implant."""

    PY_SOCKET = "py_socket"
    """Cross-platform Python client implant."""


class DeclusorTransports(StrEnum):
    """Canonical built-in transport identifiers."""

    TCP = "tcp"
    """Plain TCP byte-stream transport without additional framing or obfuscation."""

    XOR = "xor"
    """Symmetric XOR obfuscation transport stream cipher."""

    HMAC = "hmac"
    """HMAC-SHA256 integrity and authentication transport."""

    @classmethod
    def from_string(cls, value: str, /) -> "DeclusorTransports":
        """Parse transport identifier from string in a case-insensitive manner.

        Args:
            value: Transport identifier ('tcp', 'xor', or 'hmac').

        Returns:
            Matching DeclusorTransports member.

        Raises:
            ValueError: If the string does not match any built-in transport.
        """

        return _parse_str_enum(cls, value, "transport")


class TargetRuntime(StrEnum):
    """Canonical target runtime environment identifiers for M x N composition."""

    PYTHON = "python"
    """Target agent executing inside a Python 3.6+ runtime."""

    POSIX_SH = "posix_sh"
    """Target agent executing inside a POSIX/Bash shell runtime using FD 3."""


class LauncherOutputMode(StrEnum):
    """Enumeration of output delivery modes for the generated client launcher."""

    TERMINAL = "terminal"
    """Write launcher to the operator view (default behaviour)."""

    SILENT = "silent"
    """Suppress all launcher output."""

    CLIPBOARD = "clipboard"
    """Copy launcher directly to the system clipboard without operator messages."""

    FILE = "file"
    """Write launcher to a file path declared in LauncherDelivery.output_path."""


class LauncherKind(StrEnum):
    """Enumeration of client launcher delivery forms."""

    STAGED = "staged"
    """Deliver a lightweight Stage-0 loader that pulls the client over the socket."""

    STAGELESS = "stageless"
    """Deliver a complete monolithic self-contained client launcher."""

    @classmethod
    def from_string(cls, value: str, /) -> "LauncherKind":
        """Parse launcher kind from string in a case-insensitive manner.

        Args:
            value: Kind name (e.g. 'staged', 'stageless').

        Returns:
            Matching LauncherKind member.

        Raises:
            ValueError: If the string does not match any valid launcher kind.
        """

        return _parse_str_enum(cls, value, "launcher kind")


class ExecutionMode(StrEnum):
    """Enumeration of application execution modes."""

    CLI = "cli"
    """Interactive terminal REPL and prompt loop execution mode."""

    @classmethod
    def from_string(cls, value: str, /) -> "ExecutionMode":
        """Parse execution mode from string in a case-insensitive manner.

        Args:
            value: Mode name (e.g. 'cli').

        Returns:
            Matching ExecutionMode member.

        Raises:
            ValueError: If the string does not match any valid execution mode.
        """

        return _parse_str_enum(cls, value, "execution mode")


class ExitCode(IntEnum):
    """Process exit codes for CLI execution."""

    SUCCESS = 0
    """Normal successful execution."""

    FAILURE = 1
    """Runtime error or application exception."""

    USAGE_ERROR = 2
    """Command-line parsing or invocation argument error."""


class CoreRoute(StrEnum):
    """Reserved framework command routes."""

    HELP = "help"
    """Display general or command-specific usage documentation."""

    EXIT = "exit"
    """Terminate the active session and exit the application."""

    CLEAR = "clear"
    """Clear the operator console output."""


class OfficialRoute(StrEnum):
    """Standard operation command routes provided by framework controllers."""

    LOAD = "load"
    """Load a remote agent module from assets."""

    COMMAND = "command"
    """Execute a system shell command."""

    EVAL = "eval"
    """Evaluate code in the remote agent runtime."""

    SHELL = "shell"
    """Start an interactive bidirectional remote shell."""

    UPLOAD = "upload"
    """Upload a local file to the remote agent."""

    DOWNLOAD = "download"
    """Download a remote file from the target to the local host."""

    EXECUTE = "execute"
    """Transmit and execute a local script remotely."""

    INFO = "info"
    """Display active session metadata."""


class RouteCompletionMode(StrEnum):
    """Autocompletion target semantics for command arguments."""

    NONE = "none"
    """Command does not accept path-based autocompletion."""

    HOST_PATH = "host_path"
    """Complete file and directory paths on the local operator host filesystem."""

    MODULE_PATH = "module_path"
    """Complete module paths within the active implant assets/modules directory."""

    ASSET_PATH = "asset_path"
    """Complete asset file paths within the active implant assets directory."""


class OperationCode(StrEnum):
    """Enumeration of client operation codes."""

    EXEC_COMMAND = "EXECUTE_COMMAND"
    """Execute a raw shell command string via the client's operating system environment."""

    EXEC_CODE = "EXECUTE_CODE"
    """Evaluate native code directly in the target client's in-memory runtime scope."""

    EXEC_FILE = "EXECUTE_FILE"
    """Encode and transmit a local script file to be executed on the remote client."""

    STORE_FILE = "STORE_FILE"
    """Encode and store a local file onto the remote client's filesystem without execution."""

    READ_FILE = "READ_FILE"
    """Read and encode a remote file from the client's filesystem for transfer to the operator."""

    LOAD_MODULE = "LOAD_MODULE"
    """Load an on-demand payload module into the active client's memory or runtime environment."""


class ChannelType(IntEnum):
    """Enumeration of multiplexed stream transport buses (barramentos)."""

    PROCESS_EXIT = 0
    """Terminal signaling frame indicating remote command execution completion."""

    STDOUT = 1
    """Standard output stream bus from remote process execution."""

    STDERR = 2
    """Standard error stream bus from remote process execution."""

    STDIN = 3
    """Standard input and command transmission bus from server to client."""

    SIGNAL = 4
    """Out-of-band operational signals and control messages (e.g. SIGINT, stop)."""

    HEARTBEAT = 5
    """Periodic liveness probe frames verifying connection health."""


def _parse_str_enum[E: StrEnum](enum_cls: type[E], value: str, label: str, /) -> E:
    """Parse a StrEnum member from a case-insensitive string value."""

    normalized = value.strip().lower()

    for member in enum_cls:
        if member.value == normalized:
            return member

    choices = ", ".join(repr(member.value) for member in enum_cls)

    raise ValueError(f"Invalid {label}: {value!r}. Choose from: {choices}")
