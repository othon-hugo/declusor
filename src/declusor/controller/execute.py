"""Local file execution controller dispatching to ExecuteFile command."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class ExecuteArguments(contract.ControllerArguments):
    """Arguments for remote file execution."""

    filepath: str
    """Path to local script file to encode, upload, and execute remotely."""


def call_execute(
    session: contract.SessionContext,
    req: contract.IControllerRequest[ExecuteArguments],
) -> contract.ControllerResult:
    """Execute a program or script from the local system on the remote system.

    Args:
        session: Active session context.
        req: Controller request carrying the local script filepath.

    Returns:
        Continuation result keeping the interactive session open.
    """

    arguments = parse_typed_arguments(req, ExecuteArguments)

    dto = command.ExecuteFileDTO(source_path=arguments["filepath"])
    session.execute(command.ExecuteFile(dto))

    return contract.ControllerResult.for_continuation()
