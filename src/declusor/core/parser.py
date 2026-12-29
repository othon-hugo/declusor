"""Command-line argument parser, typed namespaces, and M x N session configuration builder."""

import argparse
import contextlib
import dataclasses
import difflib
import warnings
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Final

from declusor import config, contract, util

from .compatibility import ensure_session_compatibility

if TYPE_CHECKING:
    from .implant import ImplantManager
    from .transport import TransportManager


_FILE_OUTPUT_PREFIX: Final[str] = "file:"
_FILE_PLACEHOLDER_SUFFIX: Final[str] = "<path>"
_CLOSE_MATCH_CUTOFF: Final[float] = 0.6
_UNRECOGNIZED_ARGS_PREFIX: Final[str] = "unrecognized arguments:"


def _parse_launcher_output(value: str) -> tuple[config.LauncherOutputMode, Path | None]:
    """Normalize a launcher output value into its mode and optional path."""

    if not value:
        raise ValueError("launcher output cannot be empty")

    normalized = value.strip()
    lower = normalized.lower()

    if lower == config.LauncherOutputMode.TERMINAL.value:
        return config.LauncherOutputMode.TERMINAL, None

    if lower == config.LauncherOutputMode.SILENT.value:
        return config.LauncherOutputMode.SILENT, None

    if lower == config.LauncherOutputMode.CLIPBOARD.value:
        return config.LauncherOutputMode.CLIPBOARD, None

    if lower.startswith(_FILE_OUTPUT_PREFIX):
        path = normalized[len(_FILE_OUTPUT_PREFIX) :].strip()

        if not path:
            raise ValueError("output path cannot be empty in 'file:<path>' launcher output mode")

        if path == _FILE_PLACEHOLDER_SUFFIX:
            raise ValueError("replace '<path>' with a destination file path in 'file:<path>'")

        clean_path = util.validate_safe_path_string(path, label="output path")

        return config.LauncherOutputMode.FILE, Path(clean_path)

    valid = (
        f"{config.LauncherOutputMode.TERMINAL.value!r}, "
        f"{config.LauncherOutputMode.SILENT.value!r}, "
        f"{config.LauncherOutputMode.CLIPBOARD.value!r}, or 'file:<path>'"
    )

    raise ValueError(f"invalid launcher output mode: {value!r} (expected {valid})")


class DeclusorNamespace(argparse.Namespace):
    """Strongly-typed namespace for Declusor CLI arguments."""

    host: str = ""
    """Listening IP address or hostname."""

    port: int = 0
    """Listening TCP port number."""

    implant: str | None = None
    """Selected client implant name."""

    transport: str | None = None
    """Selected wire transport name."""

    mode: str = config.DEFAULT_EXECUTION_MODE.value
    """Application execution mode identifier."""

    launcher_kind: str = config.DEFAULT_LAUNCHER_KIND.value
    """Client launcher delivery kind (staged or stageless)."""

    launcher_output: str = config.DEFAULT_LAUNCHER_OUTPUT_MODE.value
    """Client launcher delivery output destination mode."""

    launcher_wrapper: str | None = None
    """Custom shell wrapper template string."""

    timeout: float | None = None
    """Network connection timeout in seconds."""

    assets_dir: Path | None = None
    """Custom assets root directory path."""

    implant_dir: Path | None = None
    """Custom external drop-in implant directory path."""

    transport_dir: Path | None = None
    """Custom external drop-in transport directory path."""


class DeclusorParser(util.Parser):
    """Parser for command-line arguments supporting dynamic implant and transport extensions."""

    class Host(str):
        """Validated host value parsed from the command line."""

        arg_name: Final = "host"
        """Positional argument destination attribute name."""

        arg_help: Final = "IP address or hostname where the service should run"
        """Help description string."""

        def __new__(cls, value: str) -> "DeclusorParser.Host":
            """Validate host string invariant against emptiness and injection characters."""

            return super().__new__(cls, util.validate_host(value, label="host"))

    class Port(int):
        """Validated TCP port parsed from the command line."""

        arg_name: Final = "port"
        """Positional argument destination attribute name."""

        arg_help: Final = "TCP port to listen on (0-65535; 0 selects an OS-assigned ephemeral port)"
        """Help description string."""

        def __new__(cls, value: int | str) -> "DeclusorParser.Port":
            """Validate TCP port range invariant between 0 and 65535."""

            if isinstance(value, (bool, float)):
                raise TypeError(f"port must be an integer, got {type(value).__name__}.")

            try:
                numeric = int(value)
            except ValueError as error:
                raise ValueError(f"port must be an integer between {config.MIN_PORT} and {config.MAX_PORT}, got {value!r}.") from error

            return super().__new__(cls, util.validate_port(numeric, label="port"))

    class Implant(str):
        """Implant name parsed from the command line."""

        arg_name: Final = "implant"
        """CLI argument destination attribute name."""

        arg_help: Final = f"target client implant responsible for handling remote execution (default: {config.DEFAULT_DECLUSOR_IMPLANT.value})"
        """Help description string."""

        arg_flags: Final = ("-i", "--implant")
        """CLI flag options."""

        def __new__(cls, value: str) -> "DeclusorParser.Implant":
            """Validate implant name invariant to ensure non-empty string."""

            if not value or not value.strip():
                raise ValueError("implant cannot be empty")

            return super().__new__(cls, value.strip())

    class Transport(str):
        """Transport name parsed from the command line."""

        arg_name: Final = "transport"
        """CLI argument destination attribute name."""

        arg_help: Final = f"wire transport protocol for the connection (default: {config.DEFAULT_DECLUSOR_TRANSPORT.value})"
        """Help description string."""

        arg_flags: Final = ("-t", "--transport")
        """CLI flag options."""

        def __new__(cls, value: str) -> "DeclusorParser.Transport":
            """Validate transport name invariant to ensure non-empty string."""

            if not value or not value.strip():
                raise ValueError("transport cannot be empty")

            return super().__new__(cls, value.strip())

    class ExecutionMode(str):
        """Execution mode argument definition."""

        arg_name: Final = "mode"
        """CLI argument destination attribute name."""

        arg_help: Final = f"runtime execution mode (default: {config.DEFAULT_EXECUTION_MODE.value})"
        """Help description string."""

        arg_flags: Final = ("-m", "--mode")
        """CLI flag options."""

        arg_choices: Final = tuple(config.ExecutionMode)
        """Permitted execution mode enum choices."""

        arg_default: Final = config.DEFAULT_EXECUTION_MODE
        """Default execution mode fallback value."""

        def __new__(cls, value: str) -> "DeclusorParser.ExecutionMode":
            """Validate and normalize execution mode choice."""

            if not value:
                raise ValueError("execution mode cannot be empty")

            mode = config.ExecutionMode.from_string(value)

            return super().__new__(cls, mode.value)

    class Timeout(float):
        """Network socket operation timeout argument definition."""

        arg_name: Final = "timeout"
        """CLI argument destination attribute name."""

        arg_help: Final = "network socket timeout in seconds (must be > 0; default: none / blocking)"
        """Help description string."""

        arg_flags: Final = ("-T", "--timeout")
        """CLI flag options."""

        def __new__(cls, value: float | str) -> "DeclusorParser.Timeout":
            """Validate timeout value invariant to ensure a positive finite float."""

            if isinstance(value, bool):
                raise ValueError(f"invalid timeout value: {value!r}")

            try:
                parsed = float(value)
            except (TypeError, ValueError) as error:
                raise ValueError(f"invalid timeout value: {value!r}") from error

            return super().__new__(cls, util.validate_timeout(parsed, allow_zero=False, label="timeout"))

    class _DirectoryPathArg(Path):
        """Base Path argument rejecting empty or whitespace-only directory strings."""

        _empty_message: str = "directory cannot be empty"
        """Validation message emitted when an empty directory path is provided."""

        def __new__(cls, *args: str | Path) -> "DeclusorParser._DirectoryPathArg":
            """Validate non-empty directory path arguments."""

            if not args or (len(args) == 1 and not str(args[0]).strip()):
                raise ValueError(cls._empty_message)

            cleaned = tuple(util.validate_safe_path_string(str(arg), label="directory") for arg in args)

            return super().__new__(cls, *cleaned)

    class AssetsDir(_DirectoryPathArg):
        """Root directory containing application assets."""

        _empty_message = "assets directory cannot be empty"
        """Validation message emitted when an empty assets directory is provided."""

        arg_name: Final = "assets_dir"
        """CLI argument destination attribute name."""

        arg_help: Final = "root directory containing client launchers, libraries, and modules (default: bundled implant assets)"
        """Help description string."""

        arg_flags: Final = ("--assets-dir",)
        """CLI flag options."""

    class ImplantDir(_DirectoryPathArg):
        """Additional directory from which implants are discovered."""

        _empty_message = "implant directory cannot be empty"
        """Validation message emitted when an empty implant directory is provided."""

        arg_name: Final = "implant_dir"
        """CLI argument destination attribute name."""

        arg_help: Final = "additional directory to discover custom drop-in implants (also scans ~/.declusor/implants)"
        """Help description string."""

        arg_flags: Final = ("--implant-dir",)
        """CLI flag options."""

    class TransportDir(_DirectoryPathArg):
        """Additional directory from which transports are discovered."""

        _empty_message = "transport directory cannot be empty"
        """Validation message emitted when an empty transport directory is provided."""

        arg_name: Final = "transport_dir"
        """CLI argument destination attribute name."""

        arg_help: Final = "additional directory to discover custom drop-in transports (also scans ~/.declusor/transports)"
        """Help description string."""

        arg_flags: Final = ("--transport-dir",)
        """CLI flag options."""

    class LauncherKind(str):
        """Launcher delivery kind argument definition."""

        arg_name: Final = "launcher_kind"
        """CLI argument destination attribute name."""

        arg_help: Final = f"client launcher kind (default: {config.DEFAULT_LAUNCHER_KIND.value})"
        """Help description string."""

        arg_flags: Final = ("-K", "--launcher-kind")
        """CLI flag options."""

        arg_choices: Final = tuple(config.LauncherKind)
        """Permitted launcher kind string choices."""

        arg_default: Final = config.DEFAULT_LAUNCHER_KIND.value
        """Default launcher kind choice."""

        def __new__(cls, value: str) -> "DeclusorParser.LauncherKind":
            """Validate and normalize launcher kind."""

            if not value:
                raise ValueError("launcher kind cannot be empty")

            kind = config.LauncherKind.from_string(value)

            return super().__new__(cls, kind.value)

    class LauncherOutput(str):
        """Launcher output mode argument definition."""

        class Choices(tuple[str, ...]):
            """Choices displayed by argparse while allowing file destinations."""

            def __contains__(self, value: object) -> bool:
                """Accept enum values and case-insensitive file destinations."""

                match value:
                    case str() if value.lower().startswith(_FILE_OUTPUT_PREFIX):
                        raw_path = value[len(_FILE_OUTPUT_PREFIX) :].strip()

                        if not raw_path or raw_path == _FILE_PLACEHOLDER_SUFFIX:
                            return False

                        try:
                            util.validate_safe_path_string(raw_path, label="output path")
                            return True
                        except ValueError:
                            return False

                return super().__contains__(value)

        arg_name: Final = "launcher_output"
        """CLI argument destination attribute name."""

        arg_help: Final = (
            f"client launcher delivery output mode; use 'file:<path>' to save to disk (default: {config.DEFAULT_LAUNCHER_OUTPUT_MODE.value})"
        )
        """Help description string."""

        arg_flags: Final = ("-O", "--launcher-output")
        """CLI flag options."""

        arg_choices: Final = Choices(
            (
                config.LauncherOutputMode.TERMINAL.value,
                config.LauncherOutputMode.SILENT.value,
                config.LauncherOutputMode.CLIPBOARD.value,
                f"{_FILE_OUTPUT_PREFIX}{_FILE_PLACEHOLDER_SUFFIX}",
            )
        )
        """Permitted launcher output mode choices."""

        arg_default: Final = config.DEFAULT_LAUNCHER_OUTPUT_MODE.value
        """Default launcher output mode value."""

        def __new__(cls, value: str) -> "DeclusorParser.LauncherOutput":
            """Validate and normalize launcher output argument value."""

            mode, path = _parse_launcher_output(value)
            normalized = f"file:{path}" if mode is config.LauncherOutputMode.FILE else mode.value

            return super().__new__(cls, normalized)

    class LauncherWrapper(str):
        """Launcher shell wrapper template argument definition."""

        arg_name: Final = "launcher_wrapper"
        """CLI argument destination attribute name."""

        arg_help: Final = "shell invocation wrapper template containing '$DECLUSOR_SCRIPT'"
        """Help description string."""

        arg_flags: Final = ("-W", "--launcher-wrapper")
        """CLI flag options."""

        def __new__(cls, value: str) -> "DeclusorParser.LauncherWrapper":
            """Validate launcher wrapper template invariant."""

            if not value or not value.strip():
                raise ValueError("launcher wrapper cannot be empty")

            return super().__new__(cls, value)

    declusor_arg_types: Final = (
        Host,
        Port,
        Implant,
        Transport,
        ExecutionMode,
        Timeout,
        LauncherOutput,
        LauncherKind,
        LauncherWrapper,
        AssetsDir,
        ImplantDir,
        TransportDir,
    )
    """Tuple of standard argument types recognized by the core Declusor engine."""

    @staticmethod
    def parse_launcher_output(value: str) -> tuple[config.LauncherOutputMode, Path | None]:
        """Convert a validated launcher output string into mode and optional destination path.

        Args:
            value: Validated launcher output string ('terminal', 'silent', 'clipboard', or 'file:<path>').

        Returns:
            Tuple of (LauncherOutputMode, Path | None).
        """

        return _parse_launcher_output(value)

    def __init__(self, name: str, description: str = "") -> None:
        """Create a parser for command-line arguments.

        Args:
            name: Program name.
            description: Short description of the application.
        """

        super().__init__(
            prog=name,
            description=description or None,
            epilog=(
                "Examples:\n"
                f"  {name} 0.0.0.0 4444\n"
                f"  {name} 0.0.0.0 4444 -i py_socket -t hmac --transport-key secret\n"
                f"  {name} 127.0.0.1 9000 -K stageless -O file:./launcher.sh\n"
                f"  {name} -i py_socket -t hmac --help"
            ),
        )

        self._configure_common_arguments()

    def _configure_common_arguments(self) -> None:
        """Configure standard positional and optional command-line flags."""

        self.add_argument(
            self.Host.arg_name,
            help=self.Host.arg_help,
            type=_wrap_cli_type(self.Host),
        )

        self.add_argument(
            self.Port.arg_name,
            help=self.Port.arg_help,
            type=_wrap_cli_type(self.Port),
        )

        self.add_argument(
            *self.Implant.arg_flags,
            help=self.Implant.arg_help,
            type=_wrap_cli_type(self.Implant),
            default=None,
        )

        self.add_argument(
            *self.Transport.arg_flags,
            help=self.Transport.arg_help,
            type=_wrap_cli_type(self.Transport),
            default=None,
        )

        self.add_argument(
            *self.ExecutionMode.arg_flags,
            help=self.ExecutionMode.arg_help,
            choices=self.ExecutionMode.arg_choices,
            default=self.ExecutionMode.arg_default,
            type=_wrap_cli_type(self.ExecutionMode),
        )

        self.add_argument(
            *self.Timeout.arg_flags,
            help=self.Timeout.arg_help,
            default=None,
            type=_wrap_cli_type(self.Timeout),
        )

        self.add_argument(
            *self.LauncherOutput.arg_flags,
            help=self.LauncherOutput.arg_help,
            choices=self.LauncherOutput.arg_choices,
            default=self.LauncherOutput.arg_default,
            type=_wrap_cli_type(self.LauncherOutput),
        )

        self.add_argument(
            *self.LauncherKind.arg_flags,
            dest=self.LauncherKind.arg_name,
            help=self.LauncherKind.arg_help,
            choices=self.LauncherKind.arg_choices,
            default=self.LauncherKind.arg_default,
            type=_wrap_cli_type(self.LauncherKind),
        )

        self.add_argument(
            *self.LauncherWrapper.arg_flags,
            help=self.LauncherWrapper.arg_help,
            default=None,
            type=_wrap_cli_type(self.LauncherWrapper),
        )

        self.add_argument(
            *self.AssetsDir.arg_flags,
            help=self.AssetsDir.arg_help,
            type=_wrap_cli_type(self.AssetsDir),
            default=None,
        )

        self.add_argument(
            *self.ImplantDir.arg_flags,
            help=self.ImplantDir.arg_help,
            type=_wrap_cli_type(self.ImplantDir),
            default=None,
        )

        self.add_argument(
            *self.TransportDir.arg_flags,
            help=self.TransportDir.arg_help,
            type=_wrap_cli_type(self.TransportDir),
            default=None,
        )

    def _build_preliminary_parser(self) -> util.Parser:
        """Build a help-free probe parser to discover extension directories and selections first."""

        probe = util.Parser(prog=self.prog, add_help=False)
        probe.add_argument(*self.Implant.arg_flags, type=self.Implant, default=None)
        probe.add_argument(*self.Transport.arg_flags, type=self.Transport, default=None)
        probe.add_argument(*self.ImplantDir.arg_flags, type=self.ImplantDir, default=None)
        probe.add_argument(*self.TransportDir.arg_flags, type=self.TransportDir, default=None)

        for arg_cls in (
            self.ExecutionMode,
            self.Timeout,
            self.LauncherOutput,
            self.LauncherKind,
            self.LauncherWrapper,
            self.AssetsDir,
        ):
            probe.add_argument(*arg_cls.arg_flags, dest=arg_cls.arg_name, default=None)

        return probe

    def parse(
        self,
        implant_manager: "ImplantManager",
        transport_manager: "TransportManager",
        argv: Sequence[str] | None = None,
        /,
    ) -> contract.SessionConfig:
        """Parse arguments and build a validated M x N session configuration.

        Args:
            implant_manager: Manager containing the client implants available to the application.
            transport_manager: Manager containing the wire transports available to the application.
            argv: Sequence of arguments to parse, excluding the program name.

        Returns:
            Validated ``SessionConfig`` pairing ``ImplantConfig`` and ``TransportConfig``.

        Raises:
            config.ParserError: If no implant/transport is available, the requested
                extension does not exist, the implant and transport are incompatible,
                or the resulting configuration is invalid.
        """

        argv_list = list(argv) if argv is not None else []
        is_help_request = _has_help_flag(argv_list)

        preliminary_args, _ = self._build_preliminary_parser().parse_known_args(
            argv_list,
            namespace=DeclusorNamespace(),
        )

        self._load_cli_extension_directory(
            implant_manager,
            preliminary_args.implant_dir,
            plural_label="implants",
            source_label="cli-implant-dir",
        )
        self._load_cli_extension_directory(
            transport_manager,
            preliminary_args.transport_dir,
            plural_label="transports",
            source_label="cli-transport-dir",
        )

        implant_cls = self._resolve_extension(
            implant_manager,
            preliminary_args.implant,
            flag_label="-i/--implant",
            preferred_default=config.DEFAULT_DECLUSOR_IMPLANT.value,
            missing_message="No client implant available.",
            not_found_error=config.ImplantNotFoundError,
            allow_missing=is_help_request,
        )
        transport_cls = self._resolve_extension(
            transport_manager,
            preliminary_args.transport,
            flag_label="-t/--transport",
            preferred_default=config.DEFAULT_DECLUSOR_TRANSPORT.value,
            missing_message="No wire transport available.",
            not_found_error=config.TransportNotFoundError,
            allow_missing=is_help_request,
        )

        active_parser = DeclusorParser(name=self.prog, description=self.description or "")
        _annotate_discovered_choices(active_parser, implant_manager, transport_manager)
        self._attach_extension_parsers(active_parser, implant_cls, transport_cls)

        try:
            args = active_parser.parse_args(argv_list, namespace=DeclusorNamespace())
        except config.ParserError as error:
            hint = _find_unselected_extension_flag_hint(
                str(error),
                implant_manager=implant_manager,
                transport_manager=transport_manager,
                selected_implant=implant_cls.name if implant_cls is not None else None,
                selected_transport=transport_cls.name if transport_cls is not None else None,
            )

            if hint:
                raise config.ParserError(f"{error} ({hint})") from error

            raise

        if implant_cls is None:
            raise config.ParserError("No client implant available.")

        if transport_cls is None:
            raise config.ParserError("No wire transport available.")

        launcher_kind = config.LauncherKind.from_string(args.launcher_kind)

        ensure_session_compatibility(
            implant_cls,
            transport_cls,
            launcher_kind=launcher_kind,
            implant_manager=implant_manager,
            transport_manager=transport_manager,
        )

        implant_config = self._build_implant_config(implant_cls, args)
        final_implant_config = self._assemble_final_implant_config(implant_config, args, launcher_kind)
        implant_cls.validate(final_implant_config)

        transport_config = self._build_transport_config(transport_cls, args)
        transport_cls.validate(transport_config)

        return contract.SessionConfig(
            implant=final_implant_config,
            transport=transport_config,
        )

    @staticmethod
    def _attach_extension_parsers(
        active_parser: "DeclusorParser",
        implant_cls: contract.ImplantExtensionType | None,
        transport_cls: contract.TransportExtensionType | None,
        /,
    ) -> None:
        """Attach implant and transport option groups while trapping flag collisions."""

        try:
            if implant_cls is not None:
                implant_group = active_parser.add_argument_group(
                    f"implant options ({implant_cls.name})",
                    description=implant_cls.description or None,
                )
                implant_cls.configure_parser(implant_group)

            if transport_cls is not None:
                transport_group = active_parser.add_argument_group(
                    f"transport options ({transport_cls.name})",
                    description=transport_cls.description or None,
                )
                transport_cls.configure_parser(transport_group)
        except argparse.ArgumentError as error:
            raise config.ParserError(f"Conflicting extension CLI option: {error}") from error

    @staticmethod
    def _load_cli_extension_directory(
        manager: "ImplantManager | TransportManager",
        extension_dir: Path | None,
        /,
        *,
        plural_label: str,
        source_label: str,
    ) -> None:
        """Load external extensions from a CLI-provided directory if specified."""

        if extension_dir is None:
            return

        if not extension_dir.is_dir():
            warnings.warn(f"Custom {plural_label} directory does not exist: {extension_dir}", config.DeclusorWarning, stacklevel=2)
            return

        manager.load_from_directory(
            extension_dir,
            source_label=source_label,
            allow_override=True,
        )

    @classmethod
    def _resolve_extension[E: type](
        cls,
        manager: "ImplantManager | TransportManager",
        requested_name: object,
        /,
        *,
        flag_label: str,
        preferred_default: str,
        missing_message: str,
        not_found_error: type[config.ImplantNotFoundError | config.TransportNotFoundError],
        allow_missing: bool = False,
    ) -> E | None:
        """Resolve and validate the target extension from available registrations."""

        available_names = manager.names()
        default_name = cls._determine_default_extension(available_names, preferred_default=preferred_default)
        extension_name = requested_name or default_name

        if not extension_name:
            if allow_missing:
                return None
            raise config.ParserError(missing_message)

        if not isinstance(extension_name, str):
            raise config.ParserError(f"argument {flag_label}: expected string, got {type(extension_name).__name__}")

        try:
            return manager.get(extension_name)  # type: ignore[return-value]
        except not_found_error as error:
            if allow_missing:
                return None

            choices = ", ".join(repr(name) for name in available_names)
            matches = difflib.get_close_matches(extension_name, available_names, n=1, cutoff=_CLOSE_MATCH_CUTOFF)
            suggestion = f"; did you mean {matches[0]!r}?" if matches else ""

            raise config.ParserError(f"argument {flag_label}: invalid choice: {extension_name!r} (choose from {choices}{suggestion})") from error

    @staticmethod
    def _determine_default_extension(available_names: Sequence[str], /, *, preferred_default: str) -> str | None:
        """Determine the default extension identifier from available registrations."""

        if preferred_default in available_names:
            return preferred_default

        if available_names:
            return available_names[0]

        return None

    def _residual_options(self, args: DeclusorNamespace, /) -> dict[str, object]:
        """Return CLI namespace keys not owned by core Declusor arguments."""

        declusor_arg_names = frozenset(t.arg_name for t in self.declusor_arg_types)
        return {key: value for key, value in vars(args).items() if key not in declusor_arg_names}

    def _build_implant_config(
        self,
        implant_cls: contract.ImplantExtensionType,
        args: DeclusorNamespace,
        /,
    ) -> contract.ImplantConfig[contract.ParsedArguments]:
        """Extract options and build base implant configuration."""

        implant_options = self._residual_options(args)
        implant_filesystem: contract.ImplantFilesystem | None = None

        if args.assets_dir is not None:
            try:
                implant_filesystem = contract.ImplantFilesystem.from_root(args.assets_dir)
            except config.ImplantValidationError as error:
                raise config.ParserError(f"argument --assets-dir: {error}") from error

        options: contract.ParsedArguments = implant_cls.extract_options(implant_options)

        return implant_cls.build_config(
            args.host,
            args.port,
            options,
            filesystem=implant_filesystem,
            mode=config.ExecutionMode(args.mode),
        )

    def _assemble_final_implant_config(
        self,
        implant_config: contract.ImplantConfig[contract.ParsedArguments],
        args: DeclusorNamespace,
        launcher_kind: config.LauncherKind,
        /,
    ) -> contract.ImplantConfig[contract.ParsedArguments]:
        """Apply global CLI overrides to implant configuration."""

        output_mode, output_path = self.parse_launcher_output(args.launcher_output)

        return dataclasses.replace(
            implant_config,
            timeout=args.timeout,
            launcher_kind=launcher_kind,
            launcher_output_mode=output_mode,
            launcher_output_path=output_path,
            launcher_wrapper=args.launcher_wrapper,
        )

    def _build_transport_config(
        self,
        transport_cls: contract.TransportExtensionType,
        args: DeclusorNamespace,
        /,
    ) -> contract.TransportConfig[contract.ParsedArguments]:
        """Extract options and build transport configuration."""

        transport_options = self._residual_options(args)
        options: contract.ParsedArguments = transport_cls.extract_options(transport_options)

        return transport_cls.build_config(
            args.host,
            args.port,
            options,
            timeout=args.timeout,
        )


def _annotate_discovered_choices(
    parser: DeclusorParser,
    implant_manager: "ImplantManager",
    transport_manager: "TransportManager",
    /,
) -> None:
    """Append discovered implant and transport names to CLI help text when available."""

    available_implants = implant_manager.names()
    available_transports = transport_manager.names()

    for action in parser._actions:
        if action.dest == DeclusorParser.Implant.arg_name and available_implants:
            choices = util.format_choices(available_implants)
            action.help = (
                "target client implant responsible for handling remote execution "
                f"(available: {choices}; default: {config.DEFAULT_DECLUSOR_IMPLANT.value!r})"
            )
        elif action.dest == DeclusorParser.Transport.arg_name and available_transports:
            choices = util.format_choices(available_transports)
            action.help = f"wire transport protocol for the connection (available: {choices}; default: {config.DEFAULT_DECLUSOR_TRANSPORT.value!r})"


def _wrap_cli_type[T](arg_type: type[T], /) -> Callable[[str], T]:
    """Wrap a domain argument type so argparse surfaces its validation reason."""

    def _convert(raw_value: str) -> T:
        try:
            return arg_type(raw_value)  # type: ignore[call-arg]
        except (TypeError, ValueError) as error:
            detail = str(error).strip()
            suffix = f" ({detail})" if detail else ""
            raise argparse.ArgumentTypeError(f"invalid {arg_type.__name__} value: {raw_value!r}{suffix}") from error

    _convert.__name__ = arg_type.__name__

    return _convert


class _OptionFlagCollector(contract.IArgumentParser):
    """Minimal IArgumentParser recorder capturing flag strings declared by extensions."""

    def __init__(self) -> None:
        """Initialize an empty flag list."""

        self.flags: list[str] = []

    def add_argument(
        self,
        *name_or_flags: str,
        action: str | type[argparse.Action] = "store",
        nargs: int | str | None = None,
        const: object = None,
        default: object = None,
        type: Callable[[str], object] = str,
        choices: Iterable[object] | None = None,
        required: bool = False,
        help: str | None = None,
        metavar: str | tuple[str, ...] | None = None,
        dest: str | None = None,
    ) -> object:
        """Record option flag tokens starting with '-'."""

        del action, nargs, const, default, type, choices, required, help, metavar, dest

        for flag in name_or_flags:
            if flag.startswith("-"):
                self.flags.append(flag)

        return None


def _collect_unselected_extension_flags(
    manager: "ImplantManager | TransportManager",
    *,
    selected_name: str | None,
) -> dict[str, list[str]]:
    """Map option flags declared by unselected extensions to their owning extension names."""

    owners_by_flag: dict[str, list[str]] = {}

    for name in manager.names():
        if name == selected_name:
            continue

        collector = _OptionFlagCollector()

        with contextlib.suppress(Exception):
            extension = manager.get(name)
            extension.configure_parser(collector)

        for flag in collector.flags:
            owners = owners_by_flag.setdefault(flag, [])
            if name not in owners:
                owners.append(name)

    return owners_by_flag


def _find_unselected_extension_flag_hint(
    error_message: str,
    /,
    *,
    implant_manager: "ImplantManager",
    transport_manager: "TransportManager",
    selected_implant: str | None,
    selected_transport: str | None,
) -> str | None:
    """Return an actionable selector hint when unrecognized flags belong to another extension."""

    if not error_message.startswith(_UNRECOGNIZED_ARGS_PREFIX):
        return None

    remainder = error_message[len(_UNRECOGNIZED_ARGS_PREFIX) :].strip()
    unknown_flags: list[str] = []

    for token in remainder.split():
        if token.startswith("-"):
            flag = token.split("=", 1)[0]
            if flag not in unknown_flags:
                unknown_flags.append(flag)

    if not unknown_flags:
        return None

    transport_flags = _collect_unselected_extension_flags(transport_manager, selected_name=selected_transport)
    implant_flags = _collect_unselected_extension_flags(implant_manager, selected_name=selected_implant)
    hints: list[str] = []

    for flag in unknown_flags:
        if owners := transport_flags.get(flag):
            owners_display = ", ".join(repr(name) for name in owners)
            hints.append(f"option {flag!r} belongs to transport {owners_display}; pass '-t {owners[0]}'")
        elif owners := implant_flags.get(flag):
            owners_display = ", ".join(repr(name) for name in owners)
            hints.append(f"option {flag!r} belongs to implant {owners_display}; pass '-i {owners[0]}'")

    return "; ".join(hints) if hints else None


def _has_help_flag(argv: Sequence[str]) -> bool:
    """Return True when ``-h`` or ``--help`` appears as an actual flag outside option values."""

    value_flags = frozenset(
        flag
        for cls in (
            DeclusorParser.Implant,
            DeclusorParser.Transport,
            DeclusorParser.ExecutionMode,
            DeclusorParser.Timeout,
            DeclusorParser.AssetsDir,
            DeclusorParser.ImplantDir,
            DeclusorParser.TransportDir,
            DeclusorParser.LauncherKind,
            DeclusorParser.LauncherOutput,
            DeclusorParser.LauncherWrapper,
        )
        for flag in cls.arg_flags
    )

    skip_next = False

    for token in argv:
        if skip_next:
            skip_next = False
            continue

        if token == "--":
            return False

        if token in ("-h", "--help"):
            return True

        if token in value_flags:
            skip_next = True

    return False
