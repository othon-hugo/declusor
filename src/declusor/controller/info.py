"""Session information controller dispatching to GetInfo command."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class InfoArguments(contract.ControllerArguments, total=False):
    """Arguments for info command."""


def call_info(
    session: contract.SessionContext,
    req: contract.IControllerRequest[InfoArguments],
) -> contract.ControllerResult:
    """Display active session metadata through the operator view."""

    parse_typed_arguments(req, InfoArguments)

    dto = command.GetInfoDTO()
    session.execute(command.GetInfo(dto))

    return contract.ControllerResult.for_continuation()
