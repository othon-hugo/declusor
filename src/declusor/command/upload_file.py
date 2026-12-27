"""Remote file upload command and parameter validation DTO."""

from dataclasses import dataclass
from pathlib import Path

from declusor import config, contract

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
        self._uploaded_size: int | None = None

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Stream remote upload response and confirm the transferred byte count."""

        super().read_response(session)

        if self._uploaded_size is not None:
            size = self._uploaded_size
        else:
            try:
                size = self._dto.source_path.stat().st_size
            except OSError:
                size = 0

        dest_display = repr(self._dto.destination_path) if self._dto.destination_path else "remote temporary path"
        session.view.write_success(f"Uploaded {self._dto.source_path.name!r} ({size} bytes) to {dest_display}.")

    def _payload(self, session: contract.SessionContext, /) -> bytes:
        """Record source file size and build the encoded upload payload."""

        try:
            self._uploaded_size = self._dto.source_path.stat().st_size
        except OSError:
            self._uploaded_size = None

        return super()._payload(session)

    def _operation_arguments(self) -> tuple[str, ...]:
        """Return destination path if configured for file upload."""

        if self._dto.destination_path:
            return (self._dto.destination_path,)

        return ()
