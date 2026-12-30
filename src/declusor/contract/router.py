"""Command routing contracts, route metadata definitions, and completion mode specifications."""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from declusor import config

if TYPE_CHECKING:
    from .controller import Controller


@dataclass(frozen=True)
class RouteHelp:
    """Short and detailed help text associated with a route."""

    short: str = ""
    """Brief single-line summary of route purpose shown in help listings."""

    complement: str = ""
    """Extended usage syntax and argument instructions shown in route details."""


@dataclass(frozen=True)
class RouteRegistration:
    """Controller, route-owned help metadata, and argument completion semantics."""

    controller: "Controller"
    """Controller function handling requests directed to this route."""

    help: RouteHelp = field(default_factory=RouteHelp)
    """Structured documentation and usage metadata for this route."""

    completion_modes: tuple[config.RouteCompletionMode, ...] = ()
    """Positional argument autocompletion policies enforced during terminal input."""

    @property
    def max_completed_args(self) -> int:
        """Return the number of positional arguments carrying completion modes."""

        return len(self.completion_modes)

    def __post_init__(self) -> None:
        """Validate that the registered controller is callable and completion modes are typed."""

        if not callable(self.controller):
            raise TypeError("RouteRegistration.controller must be callable.")

        if not isinstance(self.completion_modes, tuple):
            raise TypeError("RouteRegistration.completion_modes must be a tuple of RouteCompletionMode.")

        if not all(isinstance(mode, config.RouteCompletionMode) for mode in self.completion_modes):
            raise TypeError("RouteRegistration.completion_modes elements must be RouteCompletionMode instances.")


type RouteTable = Mapping[str, RouteRegistration]
"""Mapping of open-ended route names to their registrations."""


class IRouter(ABC):
    """Maps command names to their controller functions.

    Manages route registration (``connect``), dispatch (``locate``), and
    route-specific help metadata.
    """

    @property
    @abstractmethod
    def routes(self) -> Sequence[str]:
        """All currently registered route names.

        Returns:
            A sequence of route name strings in registration order.
        """

        raise NotImplementedError

    @abstractmethod
    def help(self, route: str, /) -> RouteHelp:
        """Return the help metadata registered for a route.

        Args:
            route: The route name to look up.

        Returns:
            The route's short and detailed help text.
        """

        raise NotImplementedError

    @abstractmethod
    def completion_modes(self, route: str, /) -> tuple[config.RouteCompletionMode, ...]:
        """Return the positional argument completion modes registered for a route.

        Args:
            route: The route name to look up.

        Returns:
            Tuple of RouteCompletionMode entries indexed by positional argument.
        """

        raise NotImplementedError

    @abstractmethod
    def connect(self, route: str, registration: RouteRegistration, /) -> None:
        """Register a controller and its help metadata under a route name.

        Args:
            route: The command name to register (leading/trailing whitespace
                is stripped automatically).
            registration: The controller and route-specific help to associate
                with *route*.

        Raises:
            config.DuplicateRouteError: If *route* is already registered.
        """

        raise NotImplementedError

    @abstractmethod
    def locate(self, route: str, /) -> "Controller":
        """Return the controller registered under *route*.

        Args:
            route: The command name to look up.

        Returns:
            The ``Controller`` callable bound to *route*.

        Raises:
            RouterError: If *route* is not registered.
        """

        raise NotImplementedError
