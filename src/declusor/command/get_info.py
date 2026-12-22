"""Session metadata inspection command formatting local session, network, and connection state via IView."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from declusor import contract, util

_SESSION_SECTION_TITLE: Final[str] = "Session Information"
_NETWORK_SECTION_TITLE: Final[str] = "Network Information"
_CONNECTION_SECTION_TITLE: Final[str] = "Connection & Assets"
_TIMESTAMP_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S UTC"
_UNKNOWN_VALUE: Final[str] = "unknown"
_NONE_VALUE: Final[str] = "none"
_INTERACTIVE_VALUE: Final[str] = "interactive"


@dataclass(frozen=True)
class GetInfoDTO:
    """Data transfer object for session metadata inspection."""


class GetInfo(contract.ICommand):
    """Collect and display local session, network, and connection metadata through the active view."""

    def __init__(
        self,
        dto: GetInfoDTO | None = None,
        /,
        *,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        """Initialize GetInfo with an optional DTO and clock provider.

        Args:
            dto: Optional DTO retained for uniform command factory signatures.
            now_provider: Optional callable returning the current UTC timestamp.
        """

        del dto
        self._now_provider: Callable[[], datetime] = now_provider if now_provider is not None else lambda: datetime.now(UTC)

    def send_request(self, session: contract.SessionContext, /) -> None:
        """No-op because session metadata is collected locally without remote traffic."""

        return None

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Format and present local session, network, and connection metadata via ``session.view``."""

        now = self._now_provider()
        sections = (
            (_SESSION_SECTION_TITLE, _collect_session_rows(session, now=now)),
            (_NETWORK_SECTION_TITLE, _collect_network_rows(session)),
            (_CONNECTION_SECTION_TITLE, _collect_connection_rows(session)),
        )

        session.view.write_message(util.format_sections(sections))


# [Internal Metadata Collection Helpers]


def _collect_session_rows(session: contract.SessionContext, /, *, now: datetime) -> tuple[tuple[str, str], ...]:
    """Extract ordered session lifecycle and composition metadata pairs."""

    meta = session.metadata
    started_at = meta.started_at
    comparable_now = now if (now.tzinfo is None) == (started_at.tzinfo is None) else now.replace(tzinfo=started_at.tzinfo)
    uptime = util.format_duration((comparable_now - started_at).total_seconds())
    launcher_kind = meta.launcher_kind.value if meta.launcher_kind is not None else _UNKNOWN_VALUE
    input_display = _INTERACTIVE_VALUE if session.input is not None else _NONE_VALUE

    return (
        ("Implant", session.implant_name or _UNKNOWN_VALUE),
        ("Transport", session.transport_name or _UNKNOWN_VALUE),
        ("Target Runtime", meta.target_runtime or _UNKNOWN_VALUE),
        ("Launcher Kind", launcher_kind),
        ("State", session.connection.state.value),
        ("Started At", started_at.strftime(_TIMESTAMP_FORMAT)),
        ("Uptime", uptime),
        ("Input", input_display),
    )


def _collect_network_rows(session: contract.SessionContext, /) -> tuple[tuple[str, str], ...]:
    """Extract ordered network endpoint and timeout metadata pairs."""

    timeout = session.connection.timeout
    timeout_display = f"{timeout:g}s" if timeout is not None else _NONE_VALUE

    return (
        ("Listener", session.metadata.listener_endpoint or _UNKNOWN_VALUE),
        ("Local Address", session.connection.local_address),
        ("Remote Peer", session.connection.peer_address),
        ("Timeout", timeout_display),
    )


def _collect_connection_rows(session: contract.SessionContext, /) -> tuple[tuple[str, str], ...]:
    """Extract ordered renderer, asset directory, and protocol-specific connection metadata pairs."""

    base_rows: list[tuple[str, str]] = [
        ("Renderer", type(session.connection.renderer).__name__),
        ("Assets Dir", str(session.implant.filesystem.assets)),
    ]
    base_rows.extend(session.connection.metadata.items())

    return tuple(base_rows)
