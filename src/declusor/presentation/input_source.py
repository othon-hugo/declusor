"""Terminal input source with readline support, command history, and path autocompletion."""

import atexit
import glob
import os
import warnings
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Final, Protocol, cast

from declusor import config, contract

_readline_module: ModuleType | None

try:
    import readline as _readline_module
except ImportError:
    _readline_module = None

_COMPLETER_DELIMS: Final[str] = " \t\n;"
_TAB_COMPLETE_BINDING: Final[str] = "tab: complete"
_EXPLICIT_RELATIVE_PREFIXES: Final[tuple[str, str]] = ("./", "../")
_MODULES_DIR_NAME: Final[str] = "modules"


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


class _LineCompleter:
    """Readline completion engine resolving command routes and scoped filesystem paths."""

    def __init__(
        self,
        *,
        readline_adapter: contract.IReadlineAdapter,
        command_routes: Sequence[str],
        assets_dir: Path | None,
        route_completions: Mapping[str, config.RouteCompletionMode] | None,
        blocked_names: frozenset[str],
        blocked_extensions: frozenset[str],
        working_dir: Path | None,
        file_lister: _FileLister,
    ) -> None:
        self._readline = readline_adapter
        self._command_routes = tuple(command_routes)
        self._assets_dir = assets_dir
        self._route_completions = route_completions
        self._blocked_names = blocked_names
        self._blocked_extensions = blocked_extensions
        self._working_dir = working_dir
        self._file_lister = file_lister

    def __call__(self, text: str, state: int) -> str | None:
        """Return the ``state``-th completion candidate for ``text``."""

        try:
            line_buffer = self._readline.get_line_buffer()
        except (RuntimeError, OSError):
            return None

        tokens = line_buffer.lstrip().split(" ", 1)

        if len(tokens) == 1:
            return self._find_command(text, state)

        leading_cmd = tokens[0]

        if leading_cmd not in self._command_routes:
            return None

        mode = self._resolve_completion_mode(leading_cmd)

        return self._complete_for_mode(mode, text, state)

    def _resolve_completion_mode(self, leading_cmd: str) -> config.RouteCompletionMode:
        """Determine the completion mode for a recognized route."""

        if self._route_completions is not None:
            return self._route_completions.get(leading_cmd, config.RouteCompletionMode.NONE)

        if self._assets_dir is None:
            return config.RouteCompletionMode.HOST_PATH

        if leading_cmd == config.OfficialRoute.LOAD.value:
            return config.RouteCompletionMode.MODULE_PATH

        if leading_cmd in (config.OfficialRoute.UPLOAD.value, config.OfficialRoute.EXECUTE.value):
            return config.RouteCompletionMode.HOST_PATH

        return config.RouteCompletionMode.ASSET_PATH

    def _complete_for_mode(self, mode: config.RouteCompletionMode, text: str, state: int) -> str | None:
        """Return the candidate at ``state`` for the given completion mode."""

        match mode:
            case config.RouteCompletionMode.HOST_PATH:
                return self._find_file(text, state, base_dir=None)
            case config.RouteCompletionMode.MODULE_PATH:
                modules_dir = self._assets_dir / _MODULES_DIR_NAME if self._assets_dir is not None else None
                base = modules_dir if modules_dir is not None and modules_dir.is_dir() else self._assets_dir
                return self._find_file(text, state, base_dir=base)
            case config.RouteCompletionMode.ASSET_PATH:
                return self._find_file(text, state, base_dir=self._assets_dir)
            case config.RouteCompletionMode.NONE:
                return None

    def _find_command(self, text: str, state: int) -> str | None:
        """Return matching command route entry at index ``state``."""

        matches = [route for route in self._command_routes if route.startswith(text)]

        return matches[state] if state < len(matches) else None

    def _find_file(self, text: str, state: int, *, base_dir: Path | None) -> str | None:
        """Return matching filesystem path entry at index ``state``."""

        matches = self._search_files(text, base_dir=base_dir)

        return matches[state] if state < len(matches) else None

    def _is_blocked(self, filename: str) -> bool:
        """Check if a candidate file or directory name is excluded."""

        if filename in self._blocked_names:
            return True

        return any(filename.endswith(ext) for ext in self._blocked_extensions)

    def _resolve_target_dir(self, search_term: str, searching_dir: str, *, base_dir: Path | None) -> str:
        """Resolve the filesystem directory to scan for completion candidates."""

        is_explicit_host_path = search_term.startswith(_EXPLICIT_RELATIVE_PREFIXES) or os.path.isabs(search_term)

        if is_explicit_host_path or base_dir is None:
            if self._working_dir is not None and not os.path.isabs(search_term):
                return str(self._working_dir / searching_dir) if searching_dir else str(self._working_dir)

            return searching_dir or "."

        return os.path.join(base_dir, searching_dir) if searching_dir else str(base_dir)

    def _search_files(self, search_term: str, *, base_dir: Path | None) -> list[str]:
        """Search for files and directories matching ``search_term``."""

        searching_dir = os.path.dirname(search_term)
        searching_file = os.path.basename(search_term)

        if any(part in self._blocked_names for part in Path(searching_dir).parts):
            return []

        target_dir = self._resolve_target_dir(search_term, searching_dir, base_dir=base_dir)
        files: list[str] = []

        try:
            pattern = glob.escape(searching_file) + "*"

            for filename in self._file_lister(pattern, root_dir=target_dir):
                if self._is_blocked(filename):
                    continue

                filepath = os.path.join(target_dir, filename)
                match_string = os.path.join(searching_dir, filename)

                if os.path.isdir(filepath):
                    files.append(os.path.join(match_string, ""))
                elif os.path.isfile(filepath):
                    files.append(match_string)
        except OSError as error:
            warnings.warn(
                f"Autocompletion skipped directory {target_dir!r}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )

        files.sort()

        return files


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
        file_lister: _FileLister | None = None,
    ) -> None:
        """Initialize terminal input source with reader function and completion exclusion filters."""

        self._reader: Callable[[str], str] = reader if reader is not None else input
        self._history_file: Path | None = None
        self._atexit_registered = False
        self._blocked_names: frozenset[str] = frozenset(blocked_names) if blocked_names is not None else config.DEFAULT_COMPLETION_BLOCKED_NAMES
        self._blocked_extensions: frozenset[str] = (
            frozenset(blocked_extensions) if blocked_extensions is not None else config.DEFAULT_COMPLETION_BLOCKED_EXTENSIONS
        )
        self._readline: contract.IReadlineAdapter = readline_adapter if readline_adapter is not None else SystemReadlineAdapter()
        self._working_dir: Path | None = working_dir
        self._file_lister: _FileLister = file_lister if file_lister is not None else glob.glob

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

        return self._reader(prompt).strip()

    def read_raw(self, prompt: str = "", /) -> str:
        """Read a raw line from standard input with newline appended."""

        raw_line = self._reader(prompt)

        return raw_line if raw_line.endswith("\n") else f"{raw_line}\n"

    def setup_completer(
        self,
        command_routes: Sequence[str],
        assets_dir: Path | None = None,
        route_completions: Mapping[str, config.RouteCompletionMode] | None = None,
        /,
        *,
        blocked_names: Collection[str] | None = None,
        blocked_extensions: Collection[str] | None = None,
    ) -> None:
        """Set up the readline completer for command line input."""

        if not self._readline.is_available:
            return

        active_blocked_names = frozenset(blocked_names) if blocked_names is not None else self._blocked_names
        active_blocked_extensions = frozenset(blocked_extensions) if blocked_extensions is not None else self._blocked_extensions

        completer = _LineCompleter(
            readline_adapter=self._readline,
            command_routes=command_routes,
            assets_dir=assets_dir,
            route_completions=route_completions,
            blocked_names=active_blocked_names,
            blocked_extensions=active_blocked_extensions,
            working_dir=self._working_dir,
            file_lister=self._file_lister,
        )

        self._readline.set_completer_delims(_COMPLETER_DELIMS)
        self._readline.set_completer(completer)
        self._readline.parse_and_bind(_TAB_COMPLETE_BINDING)

    def enable_history(self, history_file: Path, /) -> None:
        """Enable history saving and loading."""

        if not self._readline.is_available:
            return

        self._history_file = history_file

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
        """Persist history and unregister any atexit hook idempotently."""

        self._save_history()

        if self._atexit_registered:
            atexit.unregister(self._save_history)
            self._atexit_registered = False

    def _save_history(self) -> None:
        """Save history to file."""

        if not self._readline.is_available or not self._history_file:
            return

        try:
            self._history_file.parent.mkdir(parents=True, exist_ok=True)
            self._readline.write_history_file(str(self._history_file))
        except OSError as error:
            warnings.warn(
                f"Failed to write history file {self._history_file}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )
