"""Autonomous implant extension contracts, manifests, and filesystem models."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, final

from declusor import config

from ._validation import validate_endpoint_fields
from .compatibility import ImplantCapabilities
from .extension import IExtension

if TYPE_CHECKING:
    from .connection import IConnection
    from .parser import IArgumentParser, ParsedArguments
    from .router import RouteTable
    from .transport import ITransport

_SCRIPT_PLACEHOLDER: Final[str] = "$DECLUSOR_SCRIPT"
_BRACED_SCRIPT_PLACEHOLDER: Final[str] = "${DECLUSOR_SCRIPT}"

type ImplantExtensionType = type["IImplantExtension[ParsedArguments]"]
"""Concrete implant extension class type."""


@dataclass(frozen=True)
class ImplantConfig[T: ParsedArguments]:
    """Configuration produced by a client implant.

    Stores the server connection target, delivery parameters, and the
    implant-specific options produced during command-line parsing.
    """

    kind: str
    """Registered identifier of the implant implementation."""

    host: str
    """Host address used by the server."""

    port: int
    """Port used by the server."""

    options: T
    """Implant-specific configuration options, typed to the implant's TypedDict."""

    options_type: type[T]
    """The concrete TypedDict class for this implant's parsed options.

    Retained alongside ``options`` to provide static type reflection and schema metadata
    without resorting to ``Any``.
    """

    filesystem: "ImplantFilesystem"
    """Filesystem paths used by the selected implant runtime."""

    mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE
    """Application execution mode (e.g. CLI)."""

    timeout: float | None = None
    """Default network socket operation timeout in seconds."""

    launcher_kind: config.LauncherKind = config.DEFAULT_LAUNCHER_KIND
    """Delivery form for the client bootstrap script (staged or stageless)."""

    launcher_output_mode: config.LauncherOutputMode = config.DEFAULT_LAUNCHER_OUTPUT_MODE
    """Delivery mode for the generated client launcher."""

    launcher_output_path: Path | None = None
    """Destination file path when launcher_output_mode is FILE."""

    launcher_wrapper: str | None = None
    """Optional shell invocation wrapper template."""

    connect_host: str | None = None
    """Optional remote connect address embedded in client launchers when binding a wildcard host."""

    @property
    def effective_connect_host(self) -> str:
        """Return the remote address clients should dial (``connect_host`` or ``host``)."""

        return self.connect_host if self.connect_host is not None else self.host

    def __post_init__(self) -> None:
        """Enforce fail-fast invariants on implant configuration fields."""

        validate_endpoint_fields(
            owner="ImplantConfig",
            kind=self.kind,
            host=self.host,
            port=self.port,
            timeout=self.timeout,
            connect_host=self.connect_host,
        )

        if self.launcher_output_mode is config.LauncherOutputMode.FILE and self.launcher_output_path is None:
            raise ValueError("ImplantConfig.launcher_output_path must be set when launcher_output_mode is FILE.")

        if self.launcher_output_mode is not config.LauncherOutputMode.FILE and self.launcher_output_path is not None:
            raise ValueError("ImplantConfig.launcher_output_path is only valid when launcher_output_mode is FILE.")


@dataclass(frozen=True)
class ImplantFilesystem:
    """Filesystem paths used by an implant runtime."""

    root: Path
    """Root directory containing the implant directories."""

    assets: Path
    """Root directory for implant asset files."""

    launchers: Path
    """Directory containing client bootstrap templates and launcher scripts."""

    modules: Path
    """Directory containing payload modules."""

    libraries: Path
    """Directory containing reusable client standard libraries."""

    @classmethod
    def from_root(cls, root: Path, /) -> "ImplantFilesystem":
        """Build normalized filesystem paths from a root directory.

        If ``root/assets`` exists it is used as the assets directory; otherwise
        ``root`` itself is treated as the assets directory so that both
        installed packages (assets bundled inside the package) and repository
        layouts (assets in a sibling ``assets/`` directory) work without extra
        configuration.

        Args:
            root: Base directory for the implant.

        Returns:
            Immutable ``ImplantFilesystem`` derived from ``root``.

        Raises:
            config.ImplantValidationError: If the root and its ``assets`` directory do not exist.
        """

        normalized_root = root.expanduser().resolve()

        if (normalized_root / "assets").is_dir():
            assets = normalized_root / "assets"
        elif normalized_root.is_dir():
            assets = normalized_root
        else:
            raise config.ImplantValidationError(f"Implant assets directory not found at: {normalized_root}")

        return cls(
            root=normalized_root,
            assets=assets,
            launchers=assets / "launchers",
            modules=assets / "modules",
            libraries=assets / "libraries",
        )


class IImplantExtension[T: ParsedArguments](IExtension[T], ABC):
    """Extension point for registering configurable client implant implementations.

    Each autonomous implant subclasses ``ParsedArguments`` to declare its own
    typed options (e.g. ``ShellSocketConfig``), then subclasses
    ``IImplantExtension[ShellSocketConfig]`` and provides concrete
    implementations for all abstract methods.

    Implants encapsulate exclusively the target-side runtime, stager, payload
    assets, and session protocol without coupling to concrete listeners or
    wire transports.
    """

    target_runtime: str = ""
    """Target runtime environment identifier (e.g. 'python', 'bash') for M x N transport composition."""

    routes: "RouteTable" = MappingProxyType({})
    """Routes provided by this implant, keyed by their command names."""

    supported_launcher_kinds: frozenset[config.LauncherKind] = frozenset({config.LauncherKind.STAGELESS})
    """Set of launcher delivery kinds supported by this client implant."""

    supported_transports: frozenset[str] | None = None
    """Optional explicit transport allowlist; None allows any transport supporting ``target_runtime``."""

    requires_binary_stream: bool = False
    """Whether the implant protocol requires a binary-safe wire channel."""

    @classmethod
    @final
    def capabilities(cls) -> ImplantCapabilities:
        """Return the immutable capability descriptor for this implant extension."""

        return ImplantCapabilities(
            target_runtime=cls.target_runtime,
            supported_launcher_kinds=cls.supported_launcher_kinds,
            supported_transports=cls.supported_transports,
            requires_binary_stream=cls.requires_binary_stream,
        )

    @classmethod
    @abstractmethod
    def configure_parser(cls, parser: "IArgumentParser", /) -> None:
        """Register implant-specific command-line arguments.

        Args:
            parser: Argument parser that receives the implant-specific options.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> T:
        """Construct implant-specific typed options from the parsed namespace dict.

        Args:
            raw: Residual argument mapping after common keys have been removed.

        Returns:
            A fully typed instance of ``T``.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def validate(cls, implant_config: "ImplantConfig[T]", /) -> None:
        """Validate an implant configuration.

        Args:
            implant_config: Configuration produced by ``build_config``.

        Raises:
            config.ParserError: If the configuration is invalid.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: T,
        /,
        filesystem: "ImplantFilesystem | None" = None,
        mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    ) -> "ImplantConfig[T]":
        """Build an implant configuration from typed options and filesystem paths.

        Args:
            host: Host address the server will bind to.
            port: Port the server will listen on.
            options: Implant-specific options produced by ``extract_options``.
            filesystem: Resolved filesystem paths, or ``None`` to fall back to
                the implant's own bundled assets.
            mode: Application execution mode.

        Returns:
            Immutable configuration object for the selected implant.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def build_runtime(
        cls,
        implant_config: "ImplantConfig[T]",
        /,
        *,
        client_connector: str = "",
    ) -> "IImplantRuntime":
        """Build the runtime for a validated implant configuration.

        Args:
            implant_config: Configuration produced by ``build_config``.
            client_connector: Target-side transport connector snippet rendered by
                the active ``ITransportRuntime`` for this implant's ``target_runtime``.

        Returns:
            Runtime that can render the bootstrap script and create connections.
        """

        raise NotImplementedError


@dataclass(frozen=True)
class LauncherDelivery:
    """Immutable delivery envelope for a rendered client launcher.

    Carries the raw launcher payload alongside operator-controlled delivery
    options.
    """

    script: bytes
    """Raw launcher payload produced by the implant."""

    kind: config.LauncherKind = config.DEFAULT_LAUNCHER_KIND
    """Launcher delivery kind (staged or stageless)."""

    output_mode: config.LauncherOutputMode = config.DEFAULT_LAUNCHER_OUTPUT_MODE
    """How the launcher is delivered to the operator."""

    output_path: Path | None = None
    """Destination file path; required when output_mode is FILE."""

    wrapper_template: str | None = None
    """Optional shell invocation wrapper using POSIX-safe ``$DECLUSOR_SCRIPT`` placeholder syntax.

    '$DECLUSOR_SCRIPT' (or '${DECLUSOR_SCRIPT}') is substituted directly without
    altering literal '$$' or other '$VAR' references in the template.
    Example: "python3 -c '$DECLUSOR_SCRIPT'"
    """

    def __post_init__(self) -> None:
        """Validate delivery envelope invariants."""

        if self.output_mode is config.LauncherOutputMode.FILE and self.output_path is None:
            raise config.LauncherDeliveryError("output_path must be set when output_mode is FILE.")

        if self.output_path is not None and self.output_mode is not config.LauncherOutputMode.FILE:
            raise config.LauncherDeliveryError("output_path is only valid when output_mode is FILE.", output_path=self.output_path)

        if self.wrapper_template is not None:
            _render_wrapped_script(self.wrapper_template, "")

    @property
    def text(self) -> str:
        """Decode raw script bytes to UTF-8 text."""

        return self.script.decode("utf-8")

    @property
    def wrapped_text(self) -> str:
        """Return the script formatted with wrapper_template, or raw text if no wrapper is set."""

        if self.wrapper_template is None:
            return self.text

        return _render_wrapped_script(self.wrapper_template, self.text)

    def __str__(self) -> str:
        """Return the decoded script text or wrapped command for string formatting and CLI output."""

        return self.wrapped_text


def _render_wrapped_script(wrapper_template: str, payload: str) -> str:
    """Substitute ``$DECLUSOR_SCRIPT`` placeholders while enforcing POSIX shell quoting safety."""

    if not wrapper_template or not wrapper_template.strip():
        raise config.LauncherDeliveryError("Launcher wrapper template cannot be empty.")

    result: list[str] = []
    quote_state = "unquoted"
    found_placeholder = False
    index = 0
    length = len(wrapper_template)
    escaped_payload = payload.replace("'", "'\"'\"'")

    while index < length:
        char = wrapper_template[index]

        if char == "$":
            token_len = _match_script_placeholder(wrapper_template, index)

            if token_len > 0:
                if quote_state in ("double", "backtick"):
                    raise config.LauncherDeliveryError(
                        "Launcher wrapper template cannot place '$DECLUSOR_SCRIPT' inside double quotes or backticks; use single quotes."
                    )

                found_placeholder = True
                result.append(escaped_payload if quote_state == "single" else f"'{escaped_payload}'")
                index += token_len
                continue

        if quote_state == "single":
            if char == "'":
                quote_state = "unquoted"
            result.append(char)
            index += 1
            continue

        if char == "\\":
            if index + 1 >= length:
                raise config.LauncherDeliveryError("Launcher wrapper template contains a trailing unescaped backslash.")

            result.append(wrapper_template[index : index + 2])
            index += 2
            continue

        if quote_state == "unquoted":
            if char == "'":
                quote_state = "single"
            elif char == '"':
                quote_state = "double"
            elif char == "`":
                quote_state = "backtick"
        elif (quote_state == "double" and char == '"') or (quote_state == "backtick" and char == "`"):
            quote_state = "unquoted"

        result.append(char)
        index += 1

    if quote_state != "unquoted":
        raise config.LauncherDeliveryError("Launcher wrapper template contains unclosed quotes.")

    if not found_placeholder:
        raise config.LauncherDeliveryError("Launcher wrapper template must include '$DECLUSOR_SCRIPT' or '${DECLUSOR_SCRIPT}'.")

    return "".join(result)


def _match_script_placeholder(template: str, index: int) -> int:
    """Return placeholder token length at ``index`` or 0 if not a script placeholder."""

    if template.startswith(_BRACED_SCRIPT_PLACEHOLDER, index):
        return len(_BRACED_SCRIPT_PLACEHOLDER)

    if template.startswith(_SCRIPT_PLACEHOLDER, index):
        end = index + len(_SCRIPT_PLACEHOLDER)
        if end == len(template) or not (template[end].isalnum() or template[end] == "_"):
            return len(_SCRIPT_PLACEHOLDER)

    return 0


class IImplantRuntime(ABC):
    """Runtime used by the service to operate a configured client implant.

    A runtime hides implant-specific bootstrap and connection construction from
    the application service.
    """

    @property
    @abstractmethod
    def processor(self) -> "IImplantProcessor":
        """Client file store for module and library loading."""

        raise NotImplementedError

    @property
    @abstractmethod
    def launcher(self) -> LauncherDelivery:
        """Return the rendered client bootstrap delivery envelope."""

        raise NotImplementedError

    def bootstrap_stage1(self, raw_transport: "ITransport", /) -> None:
        """Transmit optional Stage-1 client payload over the raw transport before wrapping.

        In staged mode, transport-agnostic Stage-0 stagers open a plain connection and
        read the Stage-1 client (which embeds the active transport connector) before
        wire-level transport wrapping and handshakes begin. Runtimes that do not require
        pre-wrap Stage-1 streaming inherit this no-op default.

        Args:
            raw_transport: Raw accepted transport channel prior to wire wrapping.
        """

        del raw_transport
        return None

    @abstractmethod
    def create_connection(self, transport: "ITransport", /) -> "IConnection":
        """Create a connection for an accepted transport channel.

        Args:
            transport: Accepted transport connected to the remote client.

        Returns:
            Connection implementation for the configured implant.
        """

        raise NotImplementedError


class IImplantProcessor(ABC):
    """File-access interface for implant-specific assets.

    Provides the application layer with a transport-agnostic handle to load
    launcher scripts, standard libraries, and on-demand modules without knowing
    the concrete filesystem layout of each implant.
    """

    @property
    @abstractmethod
    def filesystem(self) -> ImplantFilesystem:
        """Implant filesystem layout exposing launcher, library, and module asset directories."""

        raise NotImplementedError

    @abstractmethod
    def load_all_libraries(self) -> Mapping[str, bytes]:
        """Load all standard libraries as a mapping from library filename to raw content.

        Returns:
            Mapping associating library filenames with their byte contents.
        """

        raise NotImplementedError

    @abstractmethod
    def find_module(self, module_name: str, /) -> Path | None:
        """Resolve a module by name within the implant's module repository.

        Args:
            module_name: Module identifier or relative path to resolve.

        Returns:
            Resolved Path to the candidate module file if found, None otherwise.
        """

        raise NotImplementedError

    @abstractmethod
    def find_library(self, library_name: str, /) -> Path | None:
        """Resolve a standard library by name within the implant's library repository.

        Args:
            library_name: Library identifier or relative path to resolve.

        Returns:
            Resolved Path to the library file if found, None otherwise.
        """

        raise NotImplementedError

    @abstractmethod
    def load_module(self, module_path: Path, /) -> bytes:
        """Read and return raw bytes from a validated module path.

        Args:
            module_path: Validated path to the target module file.

        Returns:
            Raw binary content of the module file.
        """

        raise NotImplementedError

    @abstractmethod
    def load_library(self, library_path: Path, /) -> bytes:
        """Read and return raw bytes from a validated library path.

        Args:
            library_path: Validated path to the target library file.

        Returns:
            Raw binary content of the library file.
        """

        raise NotImplementedError

    @abstractmethod
    def render_launcher(
        self,
        host: str,
        port: int,
        /,
        *,
        kind: config.LauncherKind = config.LauncherKind.STAGELESS,
        client_connector: str = "",
    ) -> bytes:
        """Read and render the client bootstrap script for the requested launcher kind.

        Args:
            host: Host address embedded in the client script.
            port: Port embedded in the client script.
            kind: Launcher strategy kind (STAGED or STAGELESS).
            client_connector: Target-side transport connector snippet rendered by the active transport.

        Returns:
            The rendered client bootstrap script as bytes.
        """

        raise NotImplementedError
