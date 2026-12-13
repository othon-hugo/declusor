"""Local file execution controller dispatching to ExecuteFile command."""

from pathlib import Path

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
    """Execute a program or script from the local system on the remote system."""

    arguments, _ = parse_typed_arguments(req, ExecuteArguments)

    dto = command.ExecuteFileDTO(source_path=Path(arguments["filepath"]))
    session.execute(command.ExecuteFile(dto))

    return contract.ControllerResult.for_continuation()
