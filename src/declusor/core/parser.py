"""Command-line argument parser, typed namespaces, and M x N session configuration builder."""

import argparse
import dataclasses
import warnings
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Final

from declusor import config, contract, util

from .compatibility import ensure_session_compatibility

if TYPE_CHECKING:
    from .implant import ImplantManager
    from .transport import TransportManager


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

    if lower in (config.LauncherOutputMode.CLIPBOARD.value, "clip"):
        return config.LauncherOutputMode.CLIPBOARD, None

    if lower.startswith("file:"):
        path = normalized[5:].strip()

        if not path:
            raise ValueError("output path cannot be empty in 'file:<path>' launcher output mode")

        return config.LauncherOutputMode.FILE, Path(path)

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

        arg_help: Final = "port number to listen on for incoming connections"
        """Help description string."""

        def __new__(cls, value: int | str) -> "DeclusorParser.Port":
            """Validate TCP port range invariant between 0 and 65535."""

            if isinstance(value, bool):
                raise TypeError("port must be an integer, got bool.")

            return super().__new__(cls, util.validate_port(int(value), label="port"))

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

        arg_help: Final = "network socket timeout in seconds"
        """Help description string."""

        arg_flags: Final = ("-T", "--timeout")
        """CLI flag options."""

        def __new__(cls, value: float | str) -> "DeclusorParser.Timeout":
            """Validate timeout value invariant to ensure a positive finite float."""

            try:
                parsed = float(value)
            except (TypeError, ValueError) as error:
                raise ValueError(f"invalid timeout value: {value!r}") from error

            return super().__new__(cls, util.validate_timeout(parsed, allow_zero=False, label="timeout"))

    class AssetsDir(Path):
        """Root directory containing application assets."""

        arg_name: Final = "assets_dir"
        """CLI argument destination attribute name."""

        arg_help: Final = "root directory containing client launchers, libraries, and modules"
        """Help description string."""

        arg_flags: Final = ("--assets-dir",)
        """CLI flag options."""

        def __new__(cls, *args: str | Path) -> "DeclusorParser.AssetsDir":
            """Validate non-empty assets directory path."""

            if not args or (len(args) == 1 and not str(args[0]).strip()):
                raise ValueError("assets directory cannot be empty")

            cleaned = tuple(str(arg).strip() if isinstance(arg, str) else arg for arg in args)

            return super().__new__(cls, *cleaned)

    class ImplantDir(Path):
        """Additional directory from which implants are discovered."""

        arg_name: Final = "implant_dir"
        """CLI argument destination attribute name."""

        arg_help: Final = "additional directory to discover custom drop-in implants"
        """Help description string."""

        arg_flags: Final = ("--implant-dir",)
        """CLI flag options."""

        def __new__(cls, *args: str | Path) -> "DeclusorParser.ImplantDir":
            """Validate non-empty implant directory path."""

            if not args or (len(args) == 1 and not str(args[0]).strip()):
                raise ValueError("implant directory cannot be empty")

            cleaned = tuple(str(arg).strip() if isinstance(arg, str) else arg for arg in args)

            return super().__new__(cls, *cleaned)

    class TransportDir(Path):
        """Additional directory from which transports are discovered."""

        arg_name: Final = "transport_dir"
        """CLI argument destination attribute name."""

        arg_help: Final = "additional directory to discover custom drop-in transports"
        """Help description string."""

        arg_flags: Final = ("--transport-dir",)
        """CLI flag options."""

        def __new__(cls, *args: str | Path) -> "DeclusorParser.TransportDir":
            """Validate non-empty transport directory path."""

            if not args or (len(args) == 1 and not str(args[0]).strip()):
                raise ValueError("transport directory cannot be empty")

            cleaned = tuple(str(arg).strip() if isinstance(arg, str) else arg for arg in args)

            return super().__new__(cls, *cleaned)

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
                    case str() if value.lower().startswith("file:"):
                        return bool(value[5:].strip())

                return super().__contains__(value)

        arg_name: Final = "launcher_output"
        """CLI argument destination attribute name."""

        arg_help: Final = (
            f"client launcher delivery output mode; use 'file:<path>' to save to disk (default: {config.DEFAULT_LAUNCHER_OUTPUT_MODE.value})"
        )
        """Help description string."""

        arg_flags: Final = ("-O", "--launcher-output")
        """CLI flag options."""

        arg_choices: Final = Choices(tuple(config.LauncherOutputMode))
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

            if not value:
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
            epilog=f"Examples: {name} 0.0.0.0 4444  |  {name} 0.0.0.0 4444 -i py_socket -t hmac --transport-key secret",
        )

        self._is_configured = False
        self._configure_common_arguments()

    def _configure_common_arguments(self) -> None:
        """Configure standard positional and optional command-line flags."""

        if self._is_configured:
            return

        self.add_argument(
            self.Host.arg_name,
            help=self.Host.arg_help,
            type=self.Host,
        )

        self.add_argument(
            self.Port.arg_name,
            help=self.Port.arg_help,
            type=self.Port,
        )

        self.add_argument(
            *self.Implant.arg_flags,
            help=self.Implant.arg_help,
            type=self.Implant,
            default=None,
        )

        self.add_argument(
            *self.Transport.arg_flags,
            help=self.Transport.arg_help,
            type=self.Transport,
            default=None,
        )

        self.add_argument(
            *self.ExecutionMode.arg_flags,
            help=self.ExecutionMode.arg_help,
            choices=self.ExecutionMode.arg_choices,
            default=self.ExecutionMode.arg_default,
            type=self.ExecutionMode,
        )

        self.add_argument(
            *self.Timeout.arg_flags,
            help=self.Timeout.arg_help,
            default=None,
            type=self.Timeout,
        )

        self.add_argument(
            *self.LauncherOutput.arg_flags,
            help=self.LauncherOutput.arg_help,
            choices=self.LauncherOutput.arg_choices,
            default=self.LauncherOutput.arg_default,
            type=self.LauncherOutput,
        )

        self.add_argument(
            *self.LauncherKind.arg_flags,
            dest=self.LauncherKind.arg_name,
            help=self.LauncherKind.arg_help,
            choices=self.LauncherKind.arg_choices,
            default=self.LauncherKind.arg_default,
            type=self.LauncherKind,
        )

        self.add_argument(
            *self.LauncherWrapper.arg_flags,
            help=self.LauncherWrapper.arg_help,
            default=None,
            type=self.LauncherWrapper,
        )

        self.add_argument(
            *self.AssetsDir.arg_flags,
            help=self.AssetsDir.arg_help,
            type=self.AssetsDir,
            default=None,
        )

        self.add_argument(
            *self.ImplantDir.arg_flags,
            help=self.ImplantDir.arg_help,
            type=self.ImplantDir,
            default=None,
        )

        self.add_argument(
            *self.TransportDir.arg_flags,
            help=self.TransportDir.arg_help,
            type=self.TransportDir,
            default=None,
        )

        self._is_configured = True

    def _build_preliminary_parser(self) -> util.Parser:
        """Build a help-free probe parser to discover extension directories and selections first."""

        probe = util.Parser(prog=self.prog, add_help=False)
        probe.add_argument(*self.Implant.arg_flags, type=self.Implant, default=None)
        probe.add_argument(*self.Transport.arg_flags, type=self.Transport, default=None)
        probe.add_argument(*self.ImplantDir.arg_flags, type=self.ImplantDir, default=None)
        probe.add_argument(*self.TransportDir.arg_flags, type=self.TransportDir, default=None)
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

        self._load_cli_implant_directory(implant_manager, preliminary_args.implant_dir)
        self._load_cli_transport_directory(transport_manager, preliminary_args.transport_dir)

        implant_cls = self._resolve_implant(implant_manager, preliminary_args.implant, allow_missing=is_help_request)
        transport_cls = self._resolve_transport(transport_manager, preliminary_args.transport, allow_missing=is_help_request)

        active_parser = DeclusorParser(name=self.prog, description=self.description or "")
        _annotate_discovered_choices(active_parser, implant_manager, transport_manager)
        self._attach_extension_parsers(active_parser, implant_cls, transport_cls)

        args = active_parser.parse_args(argv_list, namespace=DeclusorNamespace())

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
                implant_group = active_parser.add_argument_group(f"implant options ({implant_cls.name})")
                implant_cls.configure_parser(implant_group)

            if transport_cls is not None:
                transport_group = active_parser.add_argument_group(f"transport options ({transport_cls.name})")
                transport_cls.configure_parser(transport_group)
        except argparse.ArgumentError as error:
            raise config.ParserError(f"Conflicting extension CLI option: {error}") from error

    def _load_cli_implant_directory(self, manager: "ImplantManager", implant_dir: Path | None, /) -> None:
        """Load external implants from CLI directory if specified."""

        if implant_dir is None:
            return

        if not implant_dir.is_dir():
            warnings.warn(f"Custom implants directory does not exist: {implant_dir}", config.DeclusorWarning, stacklevel=2)
            return

        manager.load_from_directory(
            implant_dir,
            source_label="cli-implant-dir",
            allow_override=True,
        )

    def _load_cli_transport_directory(self, manager: "TransportManager", transport_dir: Path | None, /) -> None:
        """Load external transports from CLI directory if specified."""

        if transport_dir is None:
            return

        if not transport_dir.is_dir():
            warnings.warn(f"Custom transports directory does not exist: {transport_dir}", config.DeclusorWarning, stacklevel=2)
            return

        manager.load_from_directory(
            transport_dir,
            source_label="cli-transport-dir",
            allow_override=True,
        )

    def _resolve_implant(
        self,
        manager: "ImplantManager",
        requested_implant: object,
        /,
        *,
        allow_missing: bool = False,
    ) -> contract.ImplantExtensionType | None:
        """Resolve and validate the target implant from available registrations."""

        available_implants = manager.names()
        default_implant = self._determine_default_implant(available_implants)
        implant_name = requested_implant or default_implant

        if not implant_name:
            if allow_missing:
                return None
            raise config.ParserError("No client implant available.")

        if not isinstance(implant_name, str):
            raise config.ParserError(f"argument -i/--implant: expected string, got {type(implant_name).__name__}")

        try:
            return manager.get(implant_name)
        except config.ImplantNotFoundError as error:
            if allow_missing:
                return None
            choices = ", ".join(repr(name) for name in error.available_implants)
            raise config.ParserError(f"argument -i/--implant: invalid choice: {implant_name!r} (choose from {choices})") from error

    def _resolve_transport(
        self,
        manager: "TransportManager",
        requested_transport: object,
        /,
        *,
        allow_missing: bool = False,
    ) -> contract.TransportExtensionType | None:
        """Resolve and validate the target transport from available registrations."""

        available_transports = manager.names()
        default_transport = self._determine_default_transport(available_transports)
        transport_name = requested_transport or default_transport

        if not transport_name:
            if allow_missing:
                return None
            raise config.ParserError("No wire transport available.")

        if not isinstance(transport_name, str):
            raise config.ParserError(f"argument -t/--transport: expected string, got {type(transport_name).__name__}")

        try:
            return manager.get(transport_name)
        except config.TransportNotFoundError as error:
            if allow_missing:
                return None
            choices = ", ".join(repr(name) for name in error.available_transports)
            raise config.ParserError(f"argument -t/--transport: invalid choice: {transport_name!r} (choose from {choices})") from error

    @staticmethod
    def _determine_default_implant(available_implants: Sequence[str], /) -> str | None:
        """Determine default implant identifier from available implants."""

        if config.DEFAULT_DECLUSOR_IMPLANT.value in available_implants:
            return config.DEFAULT_DECLUSOR_IMPLANT.value

        if available_implants:
            return available_implants[0]

        return None

    @staticmethod
    def _determine_default_transport(available_transports: Sequence[str], /) -> str | None:
        """Determine default transport identifier from available transports."""

        if config.DEFAULT_DECLUSOR_TRANSPORT.value in available_transports:
            return config.DEFAULT_DECLUSOR_TRANSPORT.value

        if available_transports:
            return available_transports[0]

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
        implant_filesystem = contract.ImplantFilesystem.from_root(args.assets_dir) if args.assets_dir is not None else None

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
