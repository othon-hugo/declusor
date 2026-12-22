"""Clean application termination controller signaling prompt loop teardown."""

from declusor import contract

from ._parsing import parse_typed_arguments


class ExitArguments(contract.ControllerArguments, total=False):
    """Arguments for exit command."""


def call_exit(
    session: contract.SessionContext,
    req: contract.IControllerRequest[ExitArguments],
) -> contract.ControllerResult:
    """Terminate the active interactive session gracefully.

    Args:
        session: Active session context.
        req: Controller request (must carry no arguments).

    Returns:
        Termination result signaling prompt loop exit.
    """

    parse_typed_arguments(req, ExitArguments)

    return contract.ControllerResult.for_termination()
