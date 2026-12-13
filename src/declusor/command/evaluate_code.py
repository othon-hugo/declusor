"""Native client runtime in-memory code evaluation command and DTO."""

from dataclasses import dataclass

from declusor import config

from .base import BaseRenderedCommand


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

        if not self.code or not self.code.strip():
            raise config.CommandValidationError("Code cannot be empty.", field="code", value=self.code)


class EvaluateCode(BaseRenderedCommand):
    """Evaluate raw native client runtime code on the remote client."""

    def __init__(self, dto: EvaluateCodeDTO, /) -> None:
        """Initialize EvaluateCode with validated parameters."""

        super().__init__(config.OperationCode.EXEC_CODE, dto.code)
        self._dto = dto
