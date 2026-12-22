"""File upload controller dispatching to UploadFile command."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class UploadArguments(contract.ControllerArguments):
    """Arguments for remote file upload."""

    filepath: str
    """Path to local file to encode and store on the remote system."""

    destination: str | None
    """Optional destination path on the remote system."""


def call_upload(
    session: contract.SessionContext,
    req: contract.IControllerRequest[UploadArguments],
) -> contract.ControllerResult:
    """Upload a file from the local system to the remote system.

    Args:
        session: Active session context.
        req: Controller request carrying local source and optional remote destination.

    Returns:
        Continuation result keeping the interactive session open.
    """

    arguments = parse_typed_arguments(req, UploadArguments)

    dto = command.UploadFileDTO(source_path=arguments["filepath"], destination_path=arguments.get("destination"))
    session.execute(command.UploadFile(dto))

    return contract.ControllerResult.for_continuation()
