"""Reusable implant SDK bases for asset processing, operation rendering, and launcher validation."""

import binascii
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, final

from declusor import config, contract, util

ALL_OPERATION_CODES: Final[frozenset[config.OperationCode]] = frozenset(
    {
        config.OperationCode.EXEC_COMMAND,
        config.OperationCode.EXEC_CODE,
        config.OperationCode.EXEC_FILE,
        config.OperationCode.STORE_FILE,
        config.OperationCode.READ_FILE,
        config.OperationCode.LOAD_MODULE,
    }
)
"""Complete set of canonical remote operation codes for explicit opt-in by renderers."""


def validate_implant_launchers(
    implant_config: contract.ImplantConfig[contract.ParsedArguments],
    /,
    *,
    client_filename: str,
    stager_filename: str,
) -> None:
    """Verify required client and stager launcher templates exist and stay inside launchers/."""

    launchers_dir = implant_config.filesystem.launchers
    launcher_file = launchers_dir / client_filename

    if not launcher_file.is_file():
        raise config.ParserError(f"Client launcher file does not exist: {launcher_file}")

    if not util.validate_file_relative(launcher_file, launchers_dir):
        raise config.ParserError(f"Client launcher file escapes launchers directory: {launcher_file}")

    if implant_config.launcher_kind is config.LauncherKind.STAGED:
        stager_file = launchers_dir / stager_filename

        if not stager_file.is_file():
            raise config.ParserError(f"Stager launcher file does not exist: {stager_file}")

        if not util.validate_file_relative(stager_file, launchers_dir):
            raise config.ParserError(f"Stager launcher file escapes launchers directory: {stager_file}")


class AssetProcessor(contract.IImplantProcessor):
    """Reusable filesystem processor resolving implant launchers, standard libraries, and modules."""

    def __init__(
        self,
        filesystem: contract.ImplantFilesystem,
        /,
        *,
        library_extensions: tuple[str, ...] = (),
        module_extensions: tuple[str, ...] = (),
        library_separator: bytes = b"\n",
    ) -> None:
        """Initialize the asset processor with filesystem paths and permitted extensions."""

        if filesystem is None:
            raise TypeError("AssetProcessor: 'filesystem' cannot be None.")

        if library_separator is None:
            raise TypeError("AssetProcessor: 'library_separator' cannot be None.")

        self._filesystem = filesystem
        self._library_extensions = tuple(library_extensions)
        self._module_extensions = tuple(module_extensions)
        self._library_separator = library_separator

    @property
    def filesystem(self) -> contract.ImplantFilesystem:
        """The implant filesystem layout exposing asset directories."""

        return self._filesystem

    @property
    def libraries(self) -> bytes:
        """Concatenated bootstrap standard libraries sent to the client during handshake."""

        all_libraries = self.load_all_libraries()

        return self._library_separator.join(all_libraries.values())

    def find_library(self, library_name: str, /) -> Path | None:
        """Find a standard library file by name within the implant's libraries directory."""

        if not self._library_extensions:
            return None

        return self._find_asset(library_name, base_dir=self._filesystem.libraries, extensions=self._library_extensions)

    def find_module(self, module_name: str, /) -> Path | None:
        """Find a module file by name or relative path within the implant's modules directory.

        Prefers the literal relative path first so genuine ``assets/modules/modules/*``
        layouts resolve accurately before falling back to stripping an autocompleted
        ``modules/`` prefix.
        """

        if not self._module_extensions:
            return None

        stripped = module_name.strip()
        direct = self._find_asset(stripped, base_dir=self._filesystem.modules, extensions=self._module_extensions)

        if direct is not None:
            return direct

        clean_name = stripped.removeprefix("modules/").removeprefix(f"modules{os.sep}")

        if clean_name == stripped:
            return None

        return self._find_asset(clean_name, base_dir=self._filesystem.modules, extensions=self._module_extensions)

    def load_library(self, library_path: Path | str, /) -> bytes:
        """Validate path containment and return the raw bytes of a library file."""

        path = Path(library_path)
        resolved = (self._filesystem.libraries / path).resolve() if not path.is_absolute() else path.resolve()

        return self._load_asset(
            resolved,
            base_dir=self._filesystem.libraries,
            extensions=self._library_extensions,
            kind="library",
        )

    def load_all_libraries(self) -> Mapping[str, bytes]:
        """Load all standard library files from the implant's libraries directory."""

        libraries: dict[str, bytes] = {}
        libraries_dir = self._filesystem.libraries

        if not self._library_extensions or not libraries_dir.is_dir():
            return libraries

        for item in sorted(libraries_dir.rglob("*")):
            if item.is_file() and util.validate_file_extension(item, self._library_extensions):
                rel_key = item.relative_to(libraries_dir).as_posix()
                libraries[rel_key] = self.load_library(item)

        return libraries

    def load_launcher_text(self, launcher_filename: str, /) -> str:
        """Validate path containment and return the UTF-8 text of a launcher template."""

        clean_name = util.validate_safe_path_string(launcher_filename, label="Launcher filename")
        resolved = util.ensure_file_exists(self._filesystem.launchers / clean_name)

        if not util.validate_file_relative(resolved, self._filesystem.launchers):
            raise config.StorageValidationError(
                f"Launcher path {launcher_filename!r} escapes launcher directory.",
                path=resolved,
            )

        return util.load_text_file(resolved)

    def load_module(self, module_path: Path | str, /) -> bytes:
        """Validate path containment and return the raw bytes of a module file."""

        path = Path(module_path)
        resolved = (self._filesystem.modules / path).resolve() if not path.is_absolute() else path.resolve()

        return self._load_asset(
            resolved,
            base_dir=self._filesystem.modules,
            extensions=self._module_extensions,
            kind="module",
        )

    def _find_asset(self, asset_name: str, /, *, base_dir: Path, extensions: tuple[str, ...]) -> Path | None:
        """Resolve an asset inside ``base_dir`` while enforcing relative containment."""

        try:
            clean_name = util.validate_safe_path_string(asset_name, label="Asset name")
        except (TypeError, ValueError):
            return None

        if not base_dir.is_dir():
            return None

        candidates = [base_dir / clean_name] + [base_dir / f"{clean_name}{ext}" for ext in extensions]

        for candidate in candidates:
            if not candidate.is_file():
                continue

            if not util.validate_file_relative(candidate, base_dir):
                continue

            if util.validate_file_extension(candidate, extensions):
                return candidate.resolve()

        return None

    def _load_asset(self, asset_path: Path, /, *, base_dir: Path, extensions: tuple[str, ...], kind: str) -> bytes:
        """Validate containment and extension, then load raw bytes from ``asset_path``."""

        resolved = util.ensure_file_exists(asset_path)

        if not util.validate_file_relative(resolved, base_dir):
            raise config.StorageValidationError(
                f"{kind.capitalize()} path {asset_path!r} escapes {kind} directory.",
                path=resolved,
            )

        if not util.validate_file_extension(resolved, extensions):
            raise config.StorageValidationError(
                f"Unsupported {kind} file extension: {resolved.suffix!r}",
                path=resolved,
            )

        return util.load_file(resolved)


@dataclass(frozen=True)
class BaseOperationRenderer(contract.IOperationRenderer):
    """Shared frozen base renderer implementing explicit opt-in operation dispatch and payload decoding."""

    _supported_operations: frozenset[config.OperationCode] = frozenset()
    """Explicitly supported operation codes; empty by default so unimplemented opcodes return None."""

    native_shebang_tokens: tuple[str, ...] = ()
    """Optional shebang tokens compatible with in-memory source execution (e.g. ``('python',)``)."""

    def __post_init__(self) -> None:
        """Ensure supported operations and shebang tokens remain immutable tuples/frozensets."""

        object.__setattr__(self, "_supported_operations", frozenset(self._supported_operations))
        object.__setattr__(self, "native_shebang_tokens", tuple(self.native_shebang_tokens))

    @property
    def supported_operations(self) -> frozenset[config.OperationCode]:
        """Set of operation codes supported by this renderer."""

        return self._supported_operations

    @final
    def render_operation_command(self, opcode: config.OperationCode, /, *args: object) -> str | None:
        """Dispatch an operation code and arguments to its concrete rendering method."""

        if opcode not in self._supported_operations:
            return None

        str_args = tuple(str(arg) for arg in args)

        match opcode:
            case config.OperationCode.EXEC_COMMAND:
                return self.render_exec_command(str_args[0]) if str_args else None
            case config.OperationCode.EXEC_CODE:
                return self.render_exec_code(str_args[0]) if str_args else None
            case config.OperationCode.EXEC_FILE | config.OperationCode.LOAD_MODULE:
                return self.render_payload_execution(str_args[0], *str_args[1:]) if str_args else None
            case config.OperationCode.STORE_FILE:
                return self.render_store_file(str_args[0], str_args[1] if len(str_args) > 1 else None) if str_args else None
            case config.OperationCode.READ_FILE:
                return self.render_read_file(str_args[0]) if str_args else None

    def render_exec_command(self, command: str) -> str:
        """Render a shell command execution payload."""

        raise NotImplementedError

    def render_exec_code(self, code: str) -> str:
        """Render a native runtime code evaluation payload."""

        raise NotImplementedError

    def render_store_file(self, data_b64: str, target_path: str | None = None) -> str:
        """Render a remote file storage payload."""

        raise NotImplementedError

    def render_read_file(self, remote_path: str) -> str:
        """Render a remote file read payload."""

        raise NotImplementedError

    def render_source_execution(self, source_code: str, *args: str) -> str:
        """Render an in-memory source execution payload."""

        raise NotImplementedError

    def render_binary_execution(self, data_b64: str, *args: str) -> str:
        """Render an encoded binary execution payload."""

        raise NotImplementedError

    def render_payload_execution(self, data_b64: str, *args: str) -> str:
        """Decode UTF-8 scripts matching the native runtime to source execution, else binary execution.

        Raises:
            config.CommandValidationError: If ``data_b64`` is not valid Base64.
        """

        try:
            raw_bytes = util.convert_base64_to_bytes(data_b64)
        except (binascii.Error, ValueError, TypeError) as error:
            raise config.CommandValidationError(f"Invalid Base64 payload: {error}", field="payload") from error

        try:
            source_code = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return self.render_binary_execution(data_b64, *args)

        if self.native_shebang_tokens and not _matches_native_shebang(source_code, self.native_shebang_tokens):
            return self.render_binary_execution(data_b64, *args)

        return self.render_source_execution(source_code, *args)


def _matches_native_shebang(source_code: str, tokens: tuple[str, ...]) -> bool:
    """Return True when source has no shebang or its first-line shebang names a compatible runtime."""

    if not source_code.startswith("#!"):
        return True

    first_line = source_code.splitlines()[0].lower()

    return any(token.lower() in first_line for token in tokens)
