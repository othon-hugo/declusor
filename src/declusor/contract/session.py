"""Interactive REPL session lifecycle contracts, composition configs, and context coordinators."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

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


class SessionContext:
    """Encapsulates the active client session and coordinates command execution.

    Provides access to the transport connection, operator view, optional input
    source, and implant processor, while offering ``execute(command)`` to run
    commands within this session.
    """

    def __init__(
        self,
        connection: "IConnection",
        view: "IView",
        implant_processor: "IImplantProcessor",
        input_source: "IInputSource | None" = None,
        *,
        implant_name: str | None = None,
        transport_name: str | None = None,
    ) -> None:
        """Initialize the active session context.

        Args:
            connection: Active connection to the remote client.
            view: View interface for operator output presentation.
            implant_processor: Implant processor for resolving client assets and payloads.
            input_source: Optional input source for operator command and raw input.
            implant_name: Optional active implant identifier (e.g. 'py_socket').
            transport_name: Optional active wire transport identifier (e.g. 'tcp').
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
        self._implant_name = implant_name
        self._transport_name = transport_name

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
    def implant_name(self) -> str | None:
        """Identifier of the active client implant, if provided."""

        return self._implant_name

    @property
    def transport_name(self) -> str | None:
        """Identifier of the active wire transport, if provided."""

        return self._transport_name

    def execute(self, command: "ICommand") -> None:
        """Execute a command within this session context.

        Args:
            command: The command object to execute.
        """

        command.execute(self)


class ISessionRunner(ABC):
    """Contract for executing a workflow or interaction loop over an active session."""

    @abstractmethod
    def run(self, session: "SessionContext", router: "IRouter", /) -> None:
        """Execute the workflow on *session* using *router*.

        Args:
            session: Active session context holding the connection, view, implant processor, and optional input source.
            router: Router resolving command routes to controllers.
        """

        raise NotImplementedError
