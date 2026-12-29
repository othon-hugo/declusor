"""Official route registrations, controller bindings, and default route table declarations."""

from collections.abc import Mapping
from types import MappingProxyType

from declusor import config, contract, controller

OFFICIAL_ROUTES: contract.RouteTable = MappingProxyType(
    {
        config.OfficialRoute.LOAD.value: contract.RouteRegistration(
            controller.call_load,
            contract.RouteHelp(
                "Load a module on the remote client.",
                "Usage: load <module>. Loads a module from the configured client module repository (e.g. load discovery/system).",
            ),
            completion_mode=config.RouteCompletionMode.MODULE_PATH,
        ),
        config.OfficialRoute.COMMAND.value: contract.RouteRegistration(
            controller.call_command,
            contract.RouteHelp(
                "Run a command on the remote client.",
                'Usage: command "<command line>". Executes the command and streams its output. Quote commands with spaces (e.g. command "ls -la").',
            ),
        ),
        config.OfficialRoute.EVAL.value: contract.RouteRegistration(
            controller.call_eval,
            contract.RouteHelp(
                "Evaluate code in the client runtime.",
                (
                    'Usage: eval "<code>". Executes a code snippet in the remote agent\'s native runtime. '
                    'Quote code with spaces (e.g. eval "print(1 + 1)").'
                ),
            ),
        ),
        config.OfficialRoute.SHELL.value: contract.RouteRegistration(
            controller.call_shell,
            contract.RouteHelp(
                "Start an interactive remote shell.",
                "Usage: shell. Opens an interactive shell over the active client connection (press Ctrl+C or Ctrl+D to return). Takes no arguments.",
            ),
        ),
        config.OfficialRoute.UPLOAD.value: contract.RouteRegistration(
            controller.call_upload,
            contract.RouteHelp(
                "Upload a local file to the remote client.",
                "Usage: upload <filepath> [destination]. Uploads a local file to the remote host (e.g. upload ./tool.sh /tmp/tool.sh).",
            ),
            completion_mode=config.RouteCompletionMode.HOST_PATH,
        ),
        config.OfficialRoute.DOWNLOAD.value: contract.RouteRegistration(
            controller.call_download,
            contract.RouteHelp(
                "Download a remote file from the target to the local host.",
                "Usage: download <filepath> [destination]. Downloads a remote file locally (e.g. download /etc/hostname ./).",
            ),
            completion_mode=config.RouteCompletionMode.NONE,
        ),
        config.OfficialRoute.EXECUTE.value: contract.RouteRegistration(
            controller.call_execute,
            contract.RouteHelp(
                "Execute a local script on the remote client.",
                "Usage: execute <filepath>. Sends and executes a local script remotely (e.g. execute ./enum.sh).",
            ),
            completion_mode=config.RouteCompletionMode.HOST_PATH,
        ),
        config.OfficialRoute.INFO.value: contract.RouteRegistration(
            controller.call_info,
            contract.RouteHelp(
                "Show active session metadata.",
                "Usage: info. Displays metadata about the active session (implant, transport, state, timeout). Takes no arguments.",
            ),
        ),
    }
)
"""Official routes that implant extensions may reuse or override."""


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

        if not isinstance(registration, contract.RouteRegistration):
            raise config.ImplantValidationError(f"{owner_label} route {clean_route!r} must be a RouteRegistration.")

        if clean_route in protected:
            raise config.ImplantValidationError(f"{owner_label} cannot override protected route {clean_route!r}.")

        if clean_route in normalized:
            raise config.ImplantValidationError(f"{owner_label} defines duplicate normalized route {clean_route!r}.")

        normalized[clean_route] = registration

    return normalized
