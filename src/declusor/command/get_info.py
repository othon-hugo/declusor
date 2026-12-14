"""Session metadata inspection command formatting local session state via IView."""

from dataclasses import dataclass
from typing import Final

from declusor import contract

# [Constants & Invariants]

_SECTION_TITLE: Final[str] = "Session Information"
_UNKNOWN_VALUE: Final[str] = "unknown"
_NONE_VALUE: Final[str] = "none"
_INTERACTIVE_VALUE: Final[str] = "interactive"


# [Data Transfer Object]


@dataclass(frozen=True)
class GetInfoDTO:
    """Data transfer object for session metadata inspection."""


# [Command Implementation]


class GetInfo(contract.ICommand):
    """Collect and display local session metadata through the active operator view."""

    def __init__(self, dto: GetInfoDTO | None = None, /) -> None:
        """Initialize GetInfo with an optional validated DTO."""

        self._dto = dto if dto is not None else GetInfoDTO()

    def send_request(self, session: contract.SessionContext, /) -> None:
        """No-op because session metadata is collected locally without remote traffic."""

        return None

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Format and present local session metadata via ``session.view``."""

        rows = _collect_session_metadata(session)
        formatted = _format_metadata_section(_SECTION_TITLE, rows)

        session.view.write_message(formatted)


# [Internal Formatting Helpers]


def _collect_session_metadata(session: contract.SessionContext, /) -> tuple[tuple[str, str], ...]:
    """Extract ordered local metadata pairs from the active session context."""

    timeout = session.connection.timeout
    timeout_display = f"{timeout:g}s" if timeout is not None else _NONE_VALUE
    input_display = _INTERACTIVE_VALUE if session.input is not None else _NONE_VALUE

    return (
        ("Implant", session.implant_name or _UNKNOWN_VALUE),
        ("Transport", session.transport_name or _UNKNOWN_VALUE),
        ("State", session.connection.state.value),
        ("Timeout", timeout_display),
        ("Renderer", type(session.connection.renderer).__name__),
        ("Input", input_display),
    )


def _format_metadata_section(title: str, rows: tuple[tuple[str, str], ...], /) -> str:
    """Render a titled, column-aligned key-value summary block."""

    separator = "-" * len(title)
    key_width = max(len(label) for label, _ in rows)
    body_lines = [f"{label:<{key_width}} : {value}" for label, value in rows]

    return "\n".join([title, separator, *body_lines])
