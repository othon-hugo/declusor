"""Remote module loading and staging command and parameter validation DTO."""

from dataclasses import dataclass

from declusor import config, contract, util

from .base import BaseStreamCommand, render_encoded_command


@dataclass(frozen=True)
class LoadModuleDTO:
    """Data transfer object containing parameters for loading a client module.

    Raises:
        config.CommandValidationError: If ``module_name`` is empty or consists solely of whitespace.
    """

    module_name: str
    """Non-empty module identifier or relative path (e.g. ``discovery/system``)."""

    def __post_init__(self) -> None:
        """Validate module name invariant to ensure non-empty stripped identifier."""

        if not self.module_name or not self.module_name.strip():
            raise config.CommandValidationError(
                "Module name cannot be empty.",
                field="module_name",
                value=self.module_name,
            )

        object.__setattr__(self, "module_name", self.module_name.strip())


class LoadModule(BaseStreamCommand):
    """Load an operator-selected module into the remote client."""

    def __init__(self, dto: LoadModuleDTO, /) -> None:
        """Initialize LoadModule with validated module parameters."""

        super().__init__()
        self._dto = dto

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Send the rendered module payload to the remote client."""

        session.connection.write(self._payload(session))

    def _payload(self, session: contract.SessionContext, /) -> bytes:
        """Load module from implant assets and render using the active renderer."""

        module_path = session.implant.find_module(self._dto.module_name)

        if not module_path:
            raise config.InvalidOperation(f"Module {self._dto.module_name!r} could not be found.")

        if not util.validate_file_relative(module_path, session.implant.filesystem.modules):
            raise config.InvalidOperation(f"Module path {self._dto.module_name!r} is outside the permitted modules directory.")

        module_bytes = session.implant.load_module(module_path)
        module_b64 = util.convert_to_base64(module_bytes)

        return render_encoded_command(
            session.connection.renderer,
            config.OperationCode.LOAD_MODULE,
            module_b64,
            error_message="Failed to generate script data for module loading.",
        )
