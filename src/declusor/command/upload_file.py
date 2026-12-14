"""Remote file upload command and parameter validation DTO."""

from dataclasses import dataclass
from pathlib import Path

from declusor import config

from .base import BaseFileCommand, resolve_local_source_path, validate_command_path


@dataclass(frozen=True, init=False)
class UploadFileDTO:
    """Data transfer object containing parameters for file upload.

    Raises:
        config.CommandValidationError: If paths are empty, contain null bytes, or contain control characters.
        config.StorageValidationError: If the local file does not exist or is not a regular file.
    """

    source_path: Path
    """Validated, resolved ``Path`` to an existing local file."""

    destination_path: str | None = None
    """Optional remote destination file path."""

    def __init__(
        self,
        source_path: str | Path,
        destination_path: str | None = None,
        base_dir: Path | None = None,
    ) -> None:
        """Validate local source file and remote destination path constraints."""

        validated = resolve_local_source_path(source_path, base_dir=base_dir, field="source_path")
        clean_dest = validate_command_path(destination_path, field="destination", label="Destination path") if destination_path is not None else None

        object.__setattr__(self, "source_path", validated)
        object.__setattr__(self, "destination_path", clean_dest)


class UploadFile(BaseFileCommand[UploadFileDTO]):
    """Upload and store a local file on the remote client without executing it."""

    def __init__(self, dto: UploadFileDTO, /) -> None:
        """Initialize UploadFile with validated parameters."""

        super().__init__(dto, opcode=config.OperationCode.STORE_FILE)

    def _operation_arguments(self) -> tuple[str, ...]:
        """Return destination path if configured for file upload."""

        if self._dto.destination_path:
            return (self._dto.destination_path,)

        return ()
