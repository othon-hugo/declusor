"""Interactive REPL session lifecycle contracts, composition configs, and context coordinators."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TYPE_CHECKING

from declusor import config

if TYPE_CHECKING:
    from .command import ICommand
    from .connection import IConnection
    from .implant import IImplantProcessor, ImplantConfig
    from .input_source import IInputSource
    from .parser import ParsedArguments
    from .router import IRouter
    from .transport import TransportConfig
    from .view import IView


@dataclass(frozen=True)
class SessionConfig:
    """Immutable M x N session composition pairing a validated implant and transport."""

    implant: "ImplantConfig[ParsedArguments]"
    """Validated configuration for the selected client implant."""

    transport: "TransportConfig[ParsedArguments]"
    """Validated configuration for the selected wire transport."""

    def __post_init__(self) -> None:
        """Enforce non-null composition dependencies and cross-axis endpoint consistency."""

        if self.implant is None:
            raise TypeError("SessionConfig: 'implant' cannot be None.")

        if self.transport is None:
            raise TypeError("SessionConfig: 'transport' cannot be None.")

        if self.implant.host != self.transport.host:
            raise ValueError(f"SessionConfig host mismatch: implant host {self.implant.host!r} must match transport host {self.transport.host!r}.")

        if self.implant.port != self.transport.port:
            raise ValueError(f"SessionConfig port mismatch: implant port {self.implant.port} must match transport port {self.transport.port}.")

        if self.implant.connect_host != self.transport.connect_host:
            raise ValueError(
                f"SessionConfig connect_host mismatch: implant {self.implant.connect_host!r} must match transport {self.transport.connect_host!r}."
            )

        if self.implant.host in config.WILDCARD_BIND_HOSTS and self.implant.connect_host is None:
            raise ValueError(f"SessionConfig requires 'connect_host' when binding to wildcard host {self.implant.host!r}.")

    @property
    def bind_host(self) -> str:
        """Return the local listener bind address."""

        return self.implant.host

    @property
    def connect_host(self) -> str:
        """Return the remote address clients should dial."""

        return self.implant.effective_connect_host


@dataclass(frozen=True)
class SessionMetadata:
    """Immutable local metadata describing the active session composition and network listener."""

    implant_name: str | None = None
    """Identifier of the active client implant (e.g. 'py_socket')."""

    transport_name: str | None = None
    """Identifier of the active wire transport (e.g. 'tcp')."""

    target_runtime: str | None = None
    """Target runtime environment identifier (e.g. 'python', 'bash')."""

    launcher_kind: config.LauncherKind | None = None
    """Launcher delivery strategy used to bootstrap the session."""

    listener_endpoint: str | None = None
    """Local listener endpoint that accepted this session (e.g. '0.0.0.0:4444')."""

    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    """UTC timestamp when the active session was established."""

    transport_metadata: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    """Read-only transport-layer diagnostic metadata captured from the active transport."""

    def __post_init__(self) -> None:
        """Freeze transport metadata mapping to preserve immutability."""

        object.__setattr__(self, "transport_metadata", MappingProxyType(dict(self.transport_metadata)))


class SessionContext:
    """Encapsulates the active client session and coordinates command execution.

    Provides access to the transport connection, operator view, optional input
    source, implant processor, and immutable session metadata, while offering
    ``execute(command)`` to run commands within this session.
    """

    def __init__(
        self,
        connection: "IConnection",
        view: "IView",
        implant_processor: "IImplantProcessor",
        input_source: "IInputSource | None" = None,
        *,
        metadata: SessionMetadata | None = None,
    ) -> None:
        """Initialize the active session context.

        Args:
            connection: Active connection to the remote client.
            view: View interface for operator output presentation.
            implant_processor: Implant processor for resolving client assets and payloads.
            input_source: Optional input source for operator command and raw input.
            metadata: Optional immutable metadata describing session composition and endpoints.

        Raises:
            TypeError: If ``connection``, ``view``, or ``implant_processor`` is ``None``.
        """

        if connection is None:
            raise TypeError("SessionContext: 'connection' cannot be None.")

        if view is None:
            raise TypeError("SessionContext: 'view' cannot be None.")

        if implant_processor is None:
            raise TypeError("SessionContext: 'implant_processor' cannot be None.")

        self._connection = connection
        self._view = view
        self._implant_processor = implant_processor
        self._input_source = input_source
        self._metadata = metadata if metadata is not None else SessionMetadata()

    @property
    def connection(self) -> "IConnection":
        """Active connection to the remote client."""

        return self._connection

    @property
    def view(self) -> "IView":
        """View interface for operator output presentation."""

        return self._view

    @property
    def input(self) -> "IInputSource | None":
        """Optional input source interface for operator command/input reading."""

        return self._input_source

    @property
    def implant(self) -> "IImplantProcessor":
        """Client implant processor for asset resolution and payload loading."""

        return self._implant_processor

    @property
    def metadata(self) -> SessionMetadata:
        """Immutable local metadata describing the active session composition."""

        return self._metadata

    @property
    def implant_name(self) -> str | None:
        """Identifier of the active client implant, if provided."""

        return self._metadata.implant_name

    @property
    def transport_name(self) -> str | None:
        """Identifier of the active wire transport, if provided."""

        return self._metadata.transport_name

    def execute(self, command: "ICommand") -> None:
        """Execute a command within this session context.

        Args:
            command: The command object to execute.
        """

        command.execute(self)


class ISessionRunner(ABC):
    """Contract for executing a workflow or interaction loop over an active session."""

    @property
    def exit_code(self) -> config.ExitCode:
        """Process exit code representing the outcome of the most recent ``run()`` call."""

        return config.ExitCode.SUCCESS

    @abstractmethod
    def run(self, session: "SessionContext", router: "IRouter", /) -> None:
        """Execute the workflow on *session* using *router*.

        Args:
            session: Active session context holding the connection, view, implant processor, and optional input source.
            router: Router resolving command routes to controllers.
        """

        raise NotImplementedError
