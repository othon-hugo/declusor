"""Controller request DTOs and command argument parsing implementations."""

from dataclasses import dataclass
from typing import cast

from declusor import contract, util


@dataclass(frozen=True)
class ControllerRequest[T: contract.ControllerArguments](contract.IControllerRequest[T]):
    """Concrete implementation of IControllerRequest using ``util.parse_command_arguments``."""

    request_line: str = ""
    """Raw unparsed command line input string entered by the operator."""

    def __post_init__(self) -> None:
        """Validate that ``request_line`` is a string."""

        if not isinstance(self.request_line, str):
            raise TypeError(f"ControllerRequest.request_line must be a string, got {type(self.request_line).__name__}.")

    def parse_arguments(
        self,
        definitions: contract.ArgumentDefinitions,
        allow_unknown: bool = False,
    ) -> tuple[T, list[str]]:
        """Parse command-line arguments using ``util.parse_command_arguments``.

        Args:
            definitions: Mapping of argument names to expected types.
            allow_unknown: Whether unrecognized tokens should be returned instead of raising.

        Returns:
            Tuple containing parsed argument mapping and any unrecognized tokens.
        """

        parsed, unknown = util.parse_command_arguments(
            line=self.request_line,
            definitions=definitions,
            allow_unknown=allow_unknown,
        )

        return cast(T, parsed), unknown
