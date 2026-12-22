"""Module loading controller delegating to LoadModule command."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class LoadArguments(contract.ControllerArguments):
    """Arguments for remote module loading."""

    module: str
    """Module name or identifier to load from the client module repository."""


def call_load(
    session: contract.SessionContext,
    req: contract.IControllerRequest[LoadArguments],
) -> contract.ControllerResult:
    """Load a selected module from the active implant's module repository on the remote system.

    Args:
        session: Active session context.
        req: Controller request carrying the module identifier.

    Returns:
        Continuation result keeping the interactive session open.
    """

    arguments = parse_typed_arguments(req, LoadArguments)

    dto = command.LoadModuleDTO(module_name=arguments["module"])
    session.execute(command.LoadModule(dto))

    return contract.ControllerResult.for_continuation()
