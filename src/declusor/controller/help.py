"""Interactive help controller inspecting registered routes and usage documentation."""

import difflib
from collections.abc import Callable
from typing import Final

from declusor import config, contract, util

from ._parsing import parse_typed_arguments

_HELP_ROUTE: Final[str] = config.CoreRoute.HELP.value
_NO_COMMANDS_MESSAGE: Final[str] = "No commands available."
_CLOSE_MATCH_CUTOFF: Final[float] = 0.6


class HelpArguments(contract.ControllerArguments, total=False):
    """Arguments for help command."""

    command: str | None
    """Optional command route name to query usage help for."""


def create_help_controller(
    router: contract.IRouter,
) -> Callable[[contract.SessionContext, contract.IControllerRequest[HelpArguments]], contract.ControllerResult]:
    """Create a help controller that queries ``router`` for routes and help metadata.

    Args:
        router: The application router providing registered routes and help metadata.

    Returns:
        Help controller callable.

    Raises:
        TypeError: If ``router`` is ``None``.
    """

    if router is None:
        raise TypeError("create_help_controller: 'router' cannot be None.")

    def call_help(
        session: contract.SessionContext,
        req: contract.IControllerRequest[HelpArguments],
    ) -> contract.ControllerResult:
        """Display detailed information about available commands or a specific command."""

        arguments = parse_typed_arguments(req, HelpArguments)
        raw_command = arguments.get("command")
        target_route = raw_command.strip() if isinstance(raw_command, str) else ""

        if target_route:
            _render_command_help(session, router, target_route)
        else:
            _render_command_list(session, router)

        return contract.ControllerResult.for_continuation()

    return call_help


def _render_command_help(session: contract.SessionContext, router: contract.IRouter, target_route: str) -> None:
    """Write detailed help for a single command route, or an error if unknown."""

    if target_route not in router.routes:
        matches = difflib.get_close_matches(target_route, router.routes, n=1, cutoff=_CLOSE_MATCH_CUTOFF)

        if matches:
            session.view.write_error(
                f"Unknown command: {target_route!r}. Did you mean {matches[0]!r}? Type '{_HELP_ROUTE}' to list available commands."
            )
        else:
            session.view.write_error(f"Unknown command: {target_route!r}. Type '{_HELP_ROUTE}' to list available commands.")

        return

    route_help = router.help(target_route)
    details = "\n\n".join(part for part in (route_help.short, route_help.complement) if part)
    session.view.write_message(details or target_route)


def _render_command_list(session: contract.SessionContext, router: contract.IRouter) -> None:
    """Write aligned short descriptions for all registered command routes."""

    routes = router.routes

    if not routes:
        session.view.write_message(_NO_COMMANDS_MESSAGE)
        return

    rows = [(route, router.help(route).short) for route in routes]

    for line in util.format_key_value_lines(rows):
        session.view.write_message(line)
