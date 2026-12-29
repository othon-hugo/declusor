"""Remote module loading and staging command and parameter validation DTO."""

import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from declusor import config, contract, util

from .base import BaseStreamCommand, render_encoded_command, validate_command_path

_CLOSE_MATCH_CUTOFF: Final[float] = 0.6
_MAX_MODULE_PREVIEW: Final[int] = 6


@dataclass(frozen=True)
class LoadModuleDTO:
    """Data transfer object containing parameters for loading a client module.

    Raises:
        config.CommandValidationError: If ``module_name`` is empty, contains null bytes,
            or contains ASCII control characters.
    """

    module_name: str
    """Non-empty module identifier or relative path (e.g. ``discovery/system``)."""

    def __post_init__(self) -> None:
        """Validate module name invariant to ensure safe, non-empty identifier."""

        cleaned = validate_command_path(
            self.module_name,
            field="module_name",
            label="Module name",
            command_name=config.OfficialRoute.LOAD.value,
        )

        object.__setattr__(self, "module_name", cleaned)


class LoadModule(BaseStreamCommand):
    """Load an operator-selected module into the remote client."""

    def __init__(self, dto: LoadModuleDTO, /) -> None:
        """Initialize LoadModule with validated module parameters.

        Args:
            dto: Validated module loading parameters.

        Raises:
            TypeError: If ``dto`` is ``None``.
        """

        if dto is None:
            raise TypeError("LoadModule: 'dto' cannot be None.")

        super().__init__()
        self._dto = dto

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Send the rendered module payload to the remote client."""

        session.connection.write(self._payload(session))

    def _payload(self, session: contract.SessionContext, /) -> bytes:
        """Load module from implant assets and render using the active renderer."""

        module_path = session.implant.find_module(self._dto.module_name)

        if not module_path:
            raise config.InvalidOperation(_format_missing_module_message(self._dto.module_name, session.implant.filesystem.modules))

        if not util.validate_file_relative(module_path, session.implant.filesystem.modules):
            raise config.InvalidOperation(f"Module path {self._dto.module_name!r} is outside the permitted modules directory.")

        module_bytes = session.implant.load_module(module_path)
        module_b64 = util.convert_to_base64(module_bytes)

        return render_encoded_command(
            session.connection.renderer,
            config.OperationCode.LOAD_MODULE,
            module_b64,
            error_message=f"Failed to generate script data for loading module {self._dto.module_name!r}.",
        )


def _discover_module_identifiers(modules_dir: Path, /) -> tuple[str, ...]:
    """Return sorted module identifiers inside ``modules_dir``, skipping hidden and blocked paths."""

    if not modules_dir.is_dir():
        return ()

    discovered: set[str] = set()

    for item in modules_dir.rglob("*"):
        if not item.is_file():
            continue

        rel_path = item.relative_to(modules_dir)

        if any(part.startswith(".") or part in config.DEFAULT_COMPLETION_BLOCKED_NAMES for part in rel_path.parts):
            continue

        if any(item.name.endswith(ext) for ext in config.DEFAULT_COMPLETION_BLOCKED_EXTENSIONS):
            continue

        discovered.add(rel_path.with_suffix("").as_posix())

    return tuple(sorted(discovered))


def _format_missing_module_message(requested: str, modules_dir: Path, /) -> str:
    """Format an actionable error message with close-match or available-module hints."""

    base_msg = f"Module {requested!r} could not be found."
    available = _discover_module_identifiers(modules_dir)

    if not available:
        return base_msg

    match = _find_module_suggestion(requested, available)

    if match is not None:
        return f"{base_msg} Did you mean {match!r}?"

    preview = available[:_MAX_MODULE_PREVIEW]
    preview_text = ", ".join(repr(name) for name in preview)
    remaining = len(available) - len(preview)
    overflow = f" (+{remaining} more)" if remaining > 0 else ""

    return f"{base_msg} Available modules: {preview_text}{overflow}."


def _find_module_suggestion(requested: str, available: tuple[str, ...], /) -> str | None:
    """Find the best close match for ``requested`` across full identifiers and bare stems."""

    direct_matches = difflib.get_close_matches(requested, available, n=1, cutoff=_CLOSE_MATCH_CUTOFF)

    if direct_matches:
        return direct_matches[0]

    if "/" in requested:
        return None

    stem_map: dict[str, str] = {}

    for identifier in available:
        stem_map.setdefault(Path(identifier).name, identifier)

    if requested in stem_map:
        return stem_map[requested]

    stem_matches = difflib.get_close_matches(requested, list(stem_map), n=1, cutoff=_CLOSE_MATCH_CUTOFF)

    if stem_matches:
        return stem_map[stem_matches[0]]

    return None
