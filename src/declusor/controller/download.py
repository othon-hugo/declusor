"""File download controller dispatching to DownloadFile command."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class DownloadArguments(contract.ControllerArguments):
    """Arguments for remote file download."""

    filepath: str
    """Path to the file on the remote target host."""

    destination: str | None
    """Optional destination file or directory path on the local host."""


def call_download(
    session: contract.SessionContext,
    req: contract.IControllerRequest[DownloadArguments],
) -> contract.ControllerResult:
    """Download a file from the remote target to the local filesystem.

    Args:
        session: Active session context.
        req: Controller request carrying remote source and optional local destination.

    Returns:
        Continuation result keeping the interactive session open.
    """

    arguments = parse_typed_arguments(req, DownloadArguments)

    dto = command.DownloadFileDTO(source_path=arguments["filepath"], destination_path=arguments.get("destination"))
    session.execute(command.DownloadFile(dto))

    return contract.ControllerResult.for_continuation()
