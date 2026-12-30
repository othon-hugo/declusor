"""Deterministic router test double tracking route registrations."""

from declusor import contract, core


class DummyRouter(core.Router):
    """Fully-typed router subclass recording locate() calls and supporting help overrides."""

    def __init__(self) -> None:
        """Initialize router double with dispatch call tracker."""

        super().__init__()
        self.locate_calls: list[str] = []

    def set_route_help(self, route: str, route_help: contract.RouteHelp) -> None:
        """Override the help metadata for a specific route."""

        normalized = route.strip()
        if normalized in self._route_table:
            registration = self._route_table[normalized]
            self._route_table[normalized] = contract.RouteRegistration(
                registration.controller,
                route_help,
                registration.completion_modes,
            )

    def locate(self, route: str, /) -> contract.Controller:
        """Record the lookup and delegate controller resolution to core.Router."""

        self.locate_calls.append(route.strip())

        return super().locate(route)
