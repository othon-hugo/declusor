"""Generic remote command execution controller handling standard CLI requests."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class CommandArguments(contract.ControllerArguments):
    """Arguments for command execution."""

    command: str
    """Shell command line to execute on the remote client."""


def call_command(
    session: contract.SessionContext,
    req: contract.IControllerRequest[CommandArguments],
) -> contract.ControllerResult:
    """Execute a single command on the remote system.

    Args:
        session: Active session context.
        req: Controller request carrying the shell command argument.

    Returns:
        Continuation result keeping the interactive session open.
    """

    arguments = parse_typed_arguments(req, CommandArguments)

    dto = command.ExecuteCommandDTO(command_line=arguments["command"])
    session.execute(command.ExecuteCommand(dto))

    return contract.ControllerResult.for_continuation()
