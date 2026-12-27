"""Interactive reverse shell controller launching bidirectional task streaming."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class ShellArguments(contract.ControllerArguments, total=False):
    """Arguments for interactive shell session."""


def call_shell(
    session: contract.SessionContext,
    req: contract.IControllerRequest[ShellArguments],
) -> contract.ControllerResult:
    """Launch an interactive shell session over the active connection.

    Args:
        session: Active session context.
        req: Controller request (must carry no arguments).

    Returns:
        Continuation result keeping the interactive session open after shell exit.
    """

    parse_typed_arguments(req, ShellArguments)

    dto = command.LaunchShellDTO(banner="Interactive shell started. Press Ctrl+C or Ctrl+D to return to the prompt.")
    session.execute(command.LaunchShell(dto))

    return contract.ControllerResult.for_continuation()
