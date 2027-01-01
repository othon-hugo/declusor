"""Core protected route definitions and extension route validation helpers."""

from collections.abc import Mapping

from declusor import config, contract, controller

EXIT_ROUTE = contract.RouteRegistration(
    controller.call_exit,
    contract.RouteHelp(
        "End the active session.",
        "Usage: exit. Terminates the interactive session gracefully. Takes no arguments.",
    ),
)
"""Exit route for ending the active session."""


CLEAR_ROUTE = contract.RouteRegistration(
    controller.call_clear,
    contract.RouteHelp(
        "Clear the operator console output.",
        "Usage: clear. Clears the terminal screen via the active view. Takes no arguments.",
    ),
)
"""Clear route for resetting the operator console display."""


def create_help_route(router: contract.IRouter, /) -> contract.RouteRegistration:
    """Create the protected help route bound to ``router``."""

    return contract.RouteRegistration(
        controller.create_help_controller(router),
        contract.RouteHelp(
            "Show available commands or detailed help for one command.",
            "Usage: help [command]. Without an argument, lists commands and their short descriptions.",
        ),
    )


def normalize_and_validate_routes(
    routes: object,
    /,
    *,
    owner_label: str = "Extension",
    protected: frozenset[str] = config.PROTECTED_ROUTES,
) -> dict[str, contract.RouteRegistration]:
    """Validate and normalize a route mapping into stripped route names.

    Checks protected-route overrides after stripping whitespace so padded names
    such as ``" help "`` are rejected consistently.

    Args:
        routes: Candidate mapping of route names to ``RouteRegistration`` objects.
        owner_label: Human-readable owner label used in validation errors.
        protected: Set of reserved route names that cannot be overridden.

    Returns:
        Normalized dictionary mapping stripped route names to registrations.

    Raises:
        config.ImplantValidationError: If the mapping or any entry is invalid.
    """

    if not isinstance(routes, Mapping):
        raise config.ImplantValidationError(f"{owner_label} must define 'routes' as a mapping of names to RouteRegistration values.")

    normalized: dict[str, contract.RouteRegistration] = {}

    for route, registration in routes.items():
        if not isinstance(route, str) or not route.strip():
            raise config.ImplantValidationError(f"{owner_label} must define non-empty string route names.")

        clean_route = route.strip()

        if any(char.isspace() for char in clean_route):
            raise config.ImplantValidationError(f"{owner_label} route {clean_route!r} cannot contain whitespace.")

        if not isinstance(registration, contract.RouteRegistration):
            raise config.ImplantValidationError(f"{owner_label} route {clean_route!r} must be a RouteRegistration.")

        if clean_route in protected:
            raise config.ImplantValidationError(f"{owner_label} cannot override protected route {clean_route!r}.")

        if clean_route in normalized:
            raise config.ImplantValidationError(f"{owner_label} defines duplicate normalized route {clean_route!r}.")

        normalized[clean_route] = registration

    return normalized
