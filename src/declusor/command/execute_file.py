"""Remote script file execution command and parameter validation DTO."""

from dataclasses import dataclass
from pathlib import Path

from declusor import config

from .base import BaseFileCommand, resolve_local_source_path


@dataclass(frozen=True, init=False)
class ExecuteFileDTO:
    """Data transfer object containing parameters for remote script execution.

    Raises:
        config.CommandValidationError: If the file path is empty or contains null bytes.
        config.StorageValidationError: If the file does not exist or is not a regular file.
    """

    source_path: Path
    """Validated, resolved ``Path`` to an existing local file."""

    def __init__(self, source_path: str | Path, base_dir: Path | None = None) -> None:
        """Validate source path existence and store resolved Path."""

        validated = resolve_local_source_path(source_path, base_dir=base_dir, field="source_path")
        object.__setattr__(self, "source_path", validated)


class ExecuteFile(BaseFileCommand[ExecuteFileDTO]):
    """Upload and execute a local script file on the remote client."""

    def __init__(self, dto: ExecuteFileDTO, /) -> None:
        """Initialize ExecuteFile with validated parameters."""

        super().__init__(dto, opcode=config.OperationCode.EXEC_FILE)
