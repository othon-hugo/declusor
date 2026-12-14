"""Local console clear controller delegating screen reset to IView."""

from declusor import contract

from ._parsing import parse_typed_arguments


class ClearArguments(contract.ControllerArguments, total=False):
    """Arguments for clear command."""


def call_clear(
    session: contract.SessionContext,
    req: contract.IControllerRequest[ClearArguments],
) -> contract.ControllerResult:
    """Clear the operator console output and continue the active session."""

    parse_typed_arguments(req, ClearArguments)
    session.view.clear()

    return contract.ControllerResult.for_continuation()
