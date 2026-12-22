"""Remote shell command execution command and parameter validation DTO."""

from dataclasses import dataclass

from declusor import config

from .base import BaseRenderedCommand, validate_command_text


@dataclass(frozen=True)
class ExecuteCommandDTO:
    """Data transfer object containing parameters for remote command execution.

    Raises:
        config.CommandValidationError: If ``command_line`` is empty or consists solely of whitespace.
    """

    command_line: str
    """Non-empty shell command line string."""

    def __post_init__(self) -> None:
        """Validate command line content to ensure non-empty command."""

        validate_command_text(
            self.command_line,
            field="command_line",
            label="Command line",
            command_name=config.OfficialRoute.COMMAND.value,
        )


class ExecuteCommand(BaseRenderedCommand):
    """Execute a raw shell command string on the remote client."""

    def __init__(self, dto: ExecuteCommandDTO, /) -> None:
        """Initialize ExecuteCommand with validated parameters.

        Args:
            dto: Validated command execution parameters.

        Raises:
            TypeError: If ``dto`` is ``None``.
        """

        if dto is None:
            raise TypeError("ExecuteCommand: 'dto' cannot be None.")

        super().__init__(config.OperationCode.EXEC_COMMAND, dto.command_line)
