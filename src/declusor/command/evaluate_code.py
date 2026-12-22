"""Native client runtime in-memory code evaluation command and DTO."""

from dataclasses import dataclass

from declusor import config

from .base import BaseRenderedCommand, validate_command_text


@dataclass(frozen=True)
class EvaluateCodeDTO:
    """Data transfer object containing parameters for native client code execution.

    Raises:
        config.CommandValidationError: If ``code`` is empty or consists solely of whitespace.
    """

    code: str
    """Non-empty code string to evaluate."""

    def __post_init__(self) -> None:
        """Validate code string invariant to ensure non-empty content."""

        validate_command_text(
            self.code,
            field="code",
            label="Code",
            command_name=config.OfficialRoute.EVAL.value,
        )


class EvaluateCode(BaseRenderedCommand):
    """Evaluate raw native client runtime code on the remote client."""

    def __init__(self, dto: EvaluateCodeDTO, /) -> None:
        """Initialize EvaluateCode with validated parameters.

        Args:
            dto: Validated code evaluation parameters.

        Raises:
            TypeError: If ``dto`` is ``None``.
        """

        if dto is None:
            raise TypeError("EvaluateCode: 'dto' cannot be None.")

        super().__init__(config.OperationCode.EXEC_CODE, dto.code)
