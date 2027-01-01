"""Clipboard delivery utilities supporting terminal OSC 52 and OS clipboard managers."""

import base64
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Final

from declusor import config

if TYPE_CHECKING:
    from .abstract import BinaryWriter

__all__ = [
    "CommandRunner",
    "build_osc52_sequence",
    "copy_to_clipboard",
    "default_command_runner",
    "get_clipboard_commands",
]

type CommandRunner = Callable[[list[str], bytes], bool]

_OSC52_PREFIX: Final[str] = "\x1b]52;c;"
_OSC52_SUFFIX: Final[str] = "\x07"
_PLATFORM_DARWIN: Final[str] = "darwin"
_WINDOWS_PLATFORMS: Final[frozenset[str]] = frozenset({"win32", "cygwin"})
_PLATFORM_SUNOS: Final[str] = "sunos5"
_WAYLAND_ENV_VAR: Final[str] = "WAYLAND_DISPLAY"


def copy_to_clipboard(
    text: str,
    /,
    *,
    view: "BinaryWriter | None" = None,
    command_runner: CommandRunner | None = None,
    platform: str = sys.platform,
    env: Mapping[str, str] | None = None,
    emit_osc52: bool = True,
) -> None:
    """Copy text to clipboard using OSC 52 terminal sequence and OS-specific clipboard commands.

    When ``view`` is ``None``, OSC 52 is emitted to ``sys.stdout.buffer`` only if
    stdout is attached to an interactive TTY so piped output does not mask OS
    clipboard command failures.

    Args:
        text: Text to copy to clipboard.
        view: Optional BinaryWriter to receive OSC 52 sequence.
        command_runner: Optional command runner callable for dependency injection and testing.
        platform: Target platform identifier (default: ``sys.platform``).
        env: Target environment mapping (default: ``os.environ``).
        emit_osc52: Whether to emit the OSC 52 escape sequence (default: True).

    Raises:
        config.LauncherDeliveryError: If all clipboard delivery mechanisms fail.
    """

    payload = text.encode("utf-8")
    mechanisms_succeeded = 0
    failures: list[str] = []

    if emit_osc52:
        osc52_succeeded, osc52_failure = _emit_osc52(payload, view=view)

        if osc52_succeeded:
            mechanisms_succeeded += 1
        elif osc52_failure is not None:
            failures.append(osc52_failure)

    runner = command_runner if command_runner is not None else default_command_runner
    commands = get_clipboard_commands(platform, env)

    for cmd in commands:
        if not cmd:
            continue

        cmd_payload = _encode_for_command(text, cmd[0], default_payload=payload)

        try:
            if runner(cmd, cmd_payload):
                mechanisms_succeeded += 1
                break
        except (OSError, subprocess.SubprocessError) as error:
            failures.append(f"{cmd[0]}: {type(error).__name__}: {error}")

    if mechanisms_succeeded == 0:
        details = f" Details: {'; '.join(failures)}" if failures else ""
        raise config.LauncherDeliveryError(f"Failed to copy launcher payload to system clipboard: all clipboard mechanisms failed.{details}")


def build_osc52_sequence(payload: bytes, /) -> bytes:
    """Format binary payload as an OSC 52 terminal clipboard escape sequence.

    Args:
        payload: Binary payload to encode.

    Returns:
        ASCII bytes sequence formatted as ``'\\x1b]52;c;{base64}\\x07'``.
    """

    b64_str = base64.b64encode(payload).decode("ascii")

    return f"{_OSC52_PREFIX}{b64_str}{_OSC52_SUFFIX}".encode("ascii")


def get_clipboard_commands(platform: str = sys.platform, env: Mapping[str, str] | None = None) -> list[list[str]]:
    """Determine candidate OS clipboard commands for the given platform and environment.

    Args:
        platform: Platform string (e.g. ``sys.platform``).
        env: Environment variable mapping. Defaults to ``os.environ`` if None.

    Returns:
        Ordered list of command argument lists to attempt.
    """

    if env is None:
        env = os.environ

    if platform == _PLATFORM_DARWIN:
        return [["pbcopy"]]

    if platform in _WINDOWS_PLATFORMS:
        return [["clip.exe"]]

    if platform.startswith("linux") or "bsd" in platform or platform == _PLATFORM_SUNOS:
        if env.get(_WAYLAND_ENV_VAR):
            return [
                ["wl-copy"],
                ["xclip", "-selection", "clipboard"],
                ["xsel", "-b", "-i"],
            ]

        return [
            ["xclip", "-selection", "clipboard"],
            ["xsel", "-b", "-i"],
            ["wl-copy"],
        ]

    return []


def default_command_runner(args: list[str], payload: bytes, /) -> bool:
    """Execute a system clipboard command passing payload on standard input.

    Args:
        args: Command and arguments to execute.
        payload: Binary payload to pipe to stdin.

    Returns:
        True if command completed successfully (exit code 0), False otherwise.
    """

    if not args:
        return False

    try:
        result = subprocess.run(
            args,
            input=payload,
            check=False,
            stdin=None,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=config.DEFAULT_CLIPBOARD_TIMEOUT_SECONDS,
        )

        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _encode_for_command(text: str, executable: str, /, *, default_payload: bytes) -> bytes:
    """Encode clipboard text as UTF-16LE with BOM for Windows clip.exe, else UTF-8."""

    if executable.lower() in ("clip", "clip.exe"):
        return b"\xff\xfe" + text.encode("utf-16le")

    return default_payload


def _is_stdout_tty() -> bool:
    """Return True when sys.stdout is attached to an interactive TTY."""

    try:
        return bool(sys.stdout.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def _emit_osc52(payload: bytes, *, view: "BinaryWriter | None") -> tuple[bool, str | None]:
    """Emit OSC 52 escape bytes only when stdout is an interactive TTY."""

    if not _is_stdout_tty():
        return False, "OSC 52: stdout is not a TTY"

    osc52_seq = build_osc52_sequence(payload)

    if view is not None:
        try:
            view.write_binary_data(osc52_seq)
            return True, None
        except (OSError, config.DeclusorException) as error:
            return False, f"OSC 52: {type(error).__name__}: {error}"

    try:
        sys.stdout.buffer.write(osc52_seq)
        sys.stdout.buffer.flush()
        return True, None
    except (AttributeError, OSError) as error:
        return False, f"OSC 52: {type(error).__name__}: {error}"
