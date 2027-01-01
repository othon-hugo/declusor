"""Terminal input source with readline support, command history, and cached path autocompletion."""

import atexit
import builtins
import glob
import os
import re
import sys
import warnings
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Final, Protocol, Self, cast

from declusor import config, contract, util

_readline_module: ModuleType | None

try:
    import readline as _readline_module
except ImportError:
    _readline_module = None

_COMPLETER_DELIMS: Final[str] = " \t\n;"
_TAB_COMPLETE_BINDING: Final[str] = "tab: complete"
_EXPLICIT_RELATIVE_PREFIXES: Final[tuple[str, str]] = ("./", "../")
_MODULES_DIR_NAME: Final[str] = "modules"
_HISTORY_FILE_MODE: Final[int] = 0o600
_TOKEN_SPLIT_RE: Final[re.Pattern[str]] = re.compile(r"[ \t]+")


class SystemReadlineAdapter(contract.IReadlineAdapter):
    """System readline adapter delegating to Python standard library readline module."""

    @property
    def is_available(self) -> bool:
        """Return True when an underlying readline implementation is available."""

        return _readline_module is not None

    def get_line_buffer(self) -> str:
        """Return the current contents of the readline line buffer."""

        if _readline_module is None:
            return ""

        return str(_readline_module.get_line_buffer())

    def get_completer(self) -> Callable[[str, int], str | None] | None:
        """Return the currently registered completer callable."""

        if _readline_module is None:
            return None

        return cast(Callable[[str, int], str | None] | None, _readline_module.get_completer())

    def get_completer_delims(self) -> str:
        """Return the word delimiters used for tab completion."""

        if _readline_module is None:
            return ""

        return str(_readline_module.get_completer_delims())

    def set_completer(self, completer: Callable[[str, int], str | None] | None = None, /) -> None:
        """Set the readline completer function."""

        if _readline_module is not None:
            _readline_module.set_completer(completer)

    def set_completer_delims(self, string: str, /) -> None:
        """Set the word delimiters for tab completion."""

        if _readline_module is not None:
            _readline_module.set_completer_delims(string)

    def parse_and_bind(self, line: str, /) -> None:
        """Execute a readline initialization line."""

        if _readline_module is not None:
            _readline_module.parse_and_bind(line)

    def read_history_file(self, filename: str, /) -> None:
        """Load a readline history file from disk."""

        if _readline_module is not None:
            _readline_module.read_history_file(filename)

    def write_history_file(self, filename: str, /) -> None:
        """Write the readline history buffer to disk."""

        if _readline_module is not None:
            _readline_module.write_history_file(filename)


class TerminalInputSource(contract.IInputSource):
    """Terminal input source implementation using readline for input, history, and autocomplete."""

    def __init__(
        self,
        reader: Callable[[str], str] | None = None,
        *,
        blocked_names: Collection[str] | None = None,
        blocked_extensions: Collection[str] | None = None,
        readline_adapter: contract.IReadlineAdapter | None = None,
        working_dir: Path | None = None,
        file_lister: "_FileLister | None" = None,
    ) -> None:
        """Initialize terminal input source with reader callable and completion exclusion filters.

        Args:
            reader: Optional line reader callable (defaults to built-in ``input``).
            blocked_names: Optional collection of file/directory names ignored by autocomplete.
            blocked_extensions: Optional collection of file suffixes ignored by autocomplete.
            readline_adapter: Optional readline adapter override.
            working_dir: Optional anchor directory for relative host path completions.
            file_lister: Optional glob-compatible directory lister override.

        Raises:
            TypeError: If ``reader`` is provided and not callable.
        """

        if reader is not None and not callable(reader):
            raise TypeError("TerminalInputSource: 'reader' must be callable.")

        self._reader: Callable[[str], str] = reader if reader is not None else input
        self._history_file: Path | None = None
        self._atexit_registered = False
        self._previous_completer: Callable[[str, int], str | None] | None = None
        self._previous_delims: str | None = None
        self._completer_installed = False
        self._blocked_names: frozenset[str] = frozenset(blocked_names) if blocked_names is not None else config.DEFAULT_COMPLETION_BLOCKED_NAMES
        self._blocked_extensions: frozenset[str] = (
            frozenset(blocked_extensions) if blocked_extensions is not None else config.DEFAULT_COMPLETION_BLOCKED_EXTENSIONS
        )
        self._readline: contract.IReadlineAdapter = readline_adapter if readline_adapter is not None else SystemReadlineAdapter()
        self._working_dir: Path | None = working_dir
        self._file_lister: _FileLister = file_lister if file_lister is not None else glob.glob

    @property
    def is_interactive(self) -> bool:
        """Return True only when reading from built-in ``input`` attached to a TTY."""

        if self._reader is not builtins.input:
            return False

        try:
            return bool(sys.stdin.isatty())
        except (AttributeError, OSError, ValueError):
            return False

    @property
    def readline_adapter(self) -> contract.IReadlineAdapter:
        """Return the underlying readline adapter."""

        return self._readline

    @property
    def blocked_names(self) -> frozenset[str]:
        """Names of files and directories excluded from autocompletion."""

        return self._blocked_names

    @property
    def blocked_extensions(self) -> frozenset[str]:
        """File extensions excluded from autocompletion."""

        return self._blocked_extensions

    def read_command(self, prompt: str = "", /) -> str:
        """Read a stripped command string from standard input."""

        try:
            return self._reader(prompt).strip()
        except (KeyboardInterrupt, EOFError):
            if self._reader is builtins.input and _is_interactive_tty():
                sys.stdout.write("\n")
                sys.stdout.flush()
            raise

    def read_raw(self, prompt: str = "", /) -> str:
        """Read a raw line from standard input with newline appended."""

        raw_line = self._reader(prompt)

        return raw_line if raw_line.endswith("\n") else f"{raw_line}\n"

    def setup_completer(
        self,
        command_routes: Sequence[str],
        assets_dir: Path | None = None,
        route_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None = None,
        modules_dir: Path | None = None,
        /,
        *,
        blocked_names: Collection[str] | None = None,
        blocked_extensions: Collection[str] | None = None,
    ) -> None:
        """Install the readline completer for command routes and scoped path completion."""

        if not self._readline.is_available:
            return

        if not self._completer_installed:
            self._previous_completer = self._readline.get_completer()
            self._previous_delims = self._readline.get_completer_delims()
            self._completer_installed = True

        active_blocked_names = frozenset(blocked_names) if blocked_names is not None else self._blocked_names
        active_blocked_extensions = frozenset(blocked_extensions) if blocked_extensions is not None else self._blocked_extensions

        completer = _LineCompleter(
            _CompleterConfig(
                readline_adapter=self._readline,
                command_routes=tuple(command_routes),
                assets_dir=assets_dir,
                modules_dir=modules_dir,
                route_completions=route_completions,
                blocked_names=active_blocked_names,
                blocked_extensions=active_blocked_extensions,
                working_dir=self._working_dir,
                file_lister=self._file_lister,
            )
        )

        self._readline.set_completer_delims(_COMPLETER_DELIMS)
        self._readline.set_completer(completer)
        self._readline.parse_and_bind(_TAB_COMPLETE_BINDING)

    def enable_history(self, history_file: Path, /) -> None:
        """Enable history loading and persistence to ``history_file``.

        Args:
            history_file: Path to the operator history file.

        Raises:
            config.StorageValidationError: If ``history_file`` is invalid or points to a directory.
        """

        if not self._readline.is_available:
            return

        try:
            util.validate_safe_path_string(str(history_file), label="History file")
        except (TypeError, ValueError) as error:
            raise config.StorageValidationError(str(error), path=history_file) from error

        try:
            expanded_history = history_file.expanduser()
        except RuntimeError as error:
            raise config.StorageValidationError(str(error), path=history_file) from error

        if expanded_history.is_symlink():
            raise config.StorageValidationError(f"History path {expanded_history!r} cannot be a symlink.", path=expanded_history)

        if expanded_history.exists() and expanded_history.is_dir():
            raise config.StorageValidationError(f"History path {expanded_history!r} is a directory.", path=expanded_history)

        self._history_file = expanded_history

        if self._history_file.exists():
            try:
                self._readline.read_history_file(str(self._history_file))
            except OSError as error:
                warnings.warn(
                    f"Failed to read history file {self._history_file}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )

        if not self._atexit_registered:
            atexit.register(self._save_history)
            self._atexit_registered = True

    def close(self) -> None:
        """Persist history, restore prior readline state, and unregister atexit hooks idempotently."""

        self._save_history()

        if self._atexit_registered:
            atexit.unregister(self._save_history)
            self._atexit_registered = False

        if self._completer_installed and self._readline.is_available:
            self._readline.set_completer(self._previous_completer)
            if self._previous_delims is not None:
                self._readline.set_completer_delims(self._previous_delims)
            self._completer_installed = False

    def __enter__(self) -> Self:
        """Enter context manager returning ``self``."""

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Persist history and restore readline state on context exit."""

        self.close()

    def _save_history(self) -> None:
        """Save readline history to file with owner-only permissions (``0o600``)."""

        if not self._readline.is_available or not self._history_file:
            return

        try:
            self._history_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

            if self._history_file.is_symlink():
                raise OSError(f"Refusing to write history through symlink: {self._history_file}")

            if not self._history_file.exists():
                open_flags = os.O_CREAT | os.O_WRONLY | (os.O_NOFOLLOW if sys.platform != "win32" else 0)
                os.close(os.open(self._history_file, open_flags, _HISTORY_FILE_MODE))

            self._readline.write_history_file(str(self._history_file))
            os.chmod(self._history_file, _HISTORY_FILE_MODE)
        except OSError as error:
            warnings.warn(
                f"Failed to write history file {self._history_file}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )


class _FileLister(Protocol):
    """Structural protocol for filesystem globbing and directory listing."""

    def __call__(
        self,
        pathname: str,
        *,
        root_dir: str | bytes | os.PathLike[str] | os.PathLike[bytes] | None = None,
        dir_fd: int | None = None,
        recursive: bool = False,
        include_hidden: bool = False,
    ) -> list[str]: ...


@dataclass(frozen=True)
class _CompleterConfig:
    """Immutable configuration bundle for ``_LineCompleter``."""

    readline_adapter: contract.IReadlineAdapter
    command_routes: tuple[str, ...]
    assets_dir: Path | None
    modules_dir: Path | None
    route_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None
    blocked_names: frozenset[str]
    blocked_extensions: frozenset[str]
    working_dir: Path | None
    file_lister: _FileLister


class _LineCompleter:
    """Readline completion engine resolving command routes and cached scoped filesystem paths."""

    def __init__(self, completer_config: _CompleterConfig, /) -> None:
        """Initialize the line completer from an immutable ``_CompleterConfig`` bundle."""

        self._config = completer_config
        self._cached_key: tuple[str, str] | None = None
        self._cached_matches: list[str] = []

    def __call__(self, text: str, state: int) -> str | None:
        """Return the ``state``-th completion candidate for ``text``."""

        if state < 0:
            return None

        try:
            line_buffer = self._config.readline_adapter.get_line_buffer()
        except (RuntimeError, OSError):
            return None

        cache_key = (line_buffer, text)

        if state == 0 or self._cached_key != cache_key:
            self._cached_matches = self._compute_matches(line_buffer, text)
            self._cached_key = cache_key

        return self._cached_matches[state] if state < len(self._cached_matches) else None

    def _compute_matches(self, line_buffer: str, text: str) -> list[str]:
        """Compute all matching route or filesystem candidates for the current cursor state."""

        stripped = line_buffer.lstrip()
        tokens = _TOKEN_SPLIT_RE.split(stripped, maxsplit=1)

        if len(tokens) == 1:
            return [route for route in self._config.command_routes if route.startswith(text)]

        leading_cmd, remainder = tokens[0], tokens[1]

        if leading_cmd not in self._config.command_routes:
            return []

        if leading_cmd == config.CoreRoute.HELP.value:
            if _count_completed_args(remainder) >= 1:
                return []

            return [route for route in self._config.command_routes if route.startswith(text)]

        arg_index = _count_completed_args(remainder)
        mode = self._resolve_completion_mode(leading_cmd, arg_index)

        return self._complete_for_mode(mode, text)

    def _resolve_completion_mode(self, leading_cmd: str, arg_index: int) -> config.RouteCompletionMode:
        """Determine the positional completion mode for a recognized route and argument index."""

        if self._config.route_completions is not None:
            modes = self._config.route_completions.get(leading_cmd, ())
            return modes[arg_index] if arg_index < len(modes) else config.RouteCompletionMode.NONE

        if self._config.assets_dir is None and arg_index == 0:
            return config.RouteCompletionMode.HOST_PATH

        return config.RouteCompletionMode.NONE

    def _complete_for_mode(self, mode: config.RouteCompletionMode, text: str) -> list[str]:
        """Compute candidate paths for the given completion mode."""

        match mode:
            case config.RouteCompletionMode.HOST_PATH:
                return self._search_files(text, base_dir=None, restrict_to_base=False)
            case config.RouteCompletionMode.MODULE_PATH:
                if self._config.modules_dir is not None:
                    base = self._config.modules_dir
                elif self._config.assets_dir is not None:
                    base = self._config.assets_dir / _MODULES_DIR_NAME
                else:
                    return []

                if not base.is_dir():
                    return []

                return self._search_files(text, base_dir=base, restrict_to_base=True, strip_extension=True)
            case config.RouteCompletionMode.ASSET_PATH:
                return self._search_files(text, base_dir=self._config.assets_dir, restrict_to_base=True)
            case config.RouteCompletionMode.NONE:
                return []

    def _is_blocked(self, filename: str) -> bool:
        """Check if a candidate file or directory name is excluded."""

        if filename in self._config.blocked_names:
            return True

        return any(filename.endswith(ext) for ext in self._config.blocked_extensions)

    def _resolve_target_dir(
        self,
        search_term: str,
        searching_dir: str,
        *,
        base_dir: Path | None,
        restrict_to_base: bool,
    ) -> str | None:
        """Resolve the filesystem directory to scan, enforcing containment when requested."""

        is_explicit_host_path = search_term.startswith(_EXPLICIT_RELATIVE_PREFIXES) or os.path.isabs(search_term)

        if not restrict_to_base and search_term.startswith("~"):
            expanded_dir = os.path.expanduser(searching_dir)
            if expanded_dir == searching_dir:
                return None
            return expanded_dir

        if not restrict_to_base and (is_explicit_host_path or base_dir is None):
            if self._config.working_dir is not None and not os.path.isabs(search_term):
                return str(self._config.working_dir / searching_dir) if searching_dir else str(self._config.working_dir)

            return searching_dir or "."

        if base_dir is None:
            return searching_dir or "."

        candidate = Path(base_dir) / searching_dir if searching_dir else Path(base_dir)

        if restrict_to_base and (os.path.isabs(search_term) or not util.validate_file_relative(candidate, base_dir)):
            return None

        return str(candidate)

    def _search_files(
        self,
        search_term: str,
        *,
        base_dir: Path | None,
        restrict_to_base: bool,
        strip_extension: bool = False,
    ) -> list[str]:
        """Search for files and directories matching ``search_term``."""

        if not restrict_to_base and search_term.startswith("~") and "/" not in search_term and os.sep not in search_term:
            expanded_home = os.path.expanduser(search_term)
            if expanded_home != search_term and os.path.isdir(expanded_home):
                return [os.path.join(search_term, "")]
            return []

        searching_dir = os.path.dirname(search_term)
        searching_file = os.path.basename(search_term)

        if any(part in self._config.blocked_names for part in Path(searching_dir).parts):
            return []

        target_dir = self._resolve_target_dir(
            search_term,
            searching_dir,
            base_dir=base_dir,
            restrict_to_base=restrict_to_base,
        )

        if target_dir is None:
            return []

        files: list[str] = []

        try:
            pattern = glob.escape(searching_file) + "*"

            for filename in self._config.file_lister(pattern, root_dir=target_dir):
                if self._is_blocked(filename):
                    continue

                filepath = os.path.join(target_dir, filename)
                match_string = os.path.join(searching_dir, filename)

                if os.path.isdir(filepath):
                    files.append(os.path.join(match_string, ""))
                elif os.path.isfile(filepath):
                    files.append(os.path.splitext(match_string)[0] if strip_extension else match_string)
        except OSError as error:
            warnings.warn(
                f"Autocompletion skipped directory {target_dir!r}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )

        files.sort()

        return files


def _is_interactive_tty() -> bool:
    """Return True when both standard input and standard output are interactive TTYs."""

    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, OSError):
        return False


def _count_completed_args(remainder: str) -> int:
    """Count completed quote-aware argument tokens before the current cursor position."""

    in_quote: str | None = None
    escaped = False
    in_token = False
    completed = 0

    for char in remainder:
        if escaped:
            escaped = False
            in_token = True
            continue

        if char == "\\" and in_quote != "'":
            escaped = True
            in_token = True
            continue

        if in_quote is not None:
            if char == in_quote:
                in_quote = None
            in_token = True
            continue

        if char in ("'", '"'):
            in_quote = char
            in_token = True
            continue

        if char in (" ", "\t"):
            if in_token:
                completed += 1
                in_token = False
            continue

        in_token = True

    return completed
