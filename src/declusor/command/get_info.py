"""Session metadata inspection command formatting local session, network, and connection state via IView."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from declusor import config, contract, util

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
        """Initialize GetInfo with an optional validated DTO and clock provider."""

        self._dto = dto if dto is not None else GetInfoDTO()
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
    uptime = util.format_duration((now - started_at).total_seconds())
    launcher_kind = meta.launcher_kind.value if meta.launcher_kind is not None else _UNKNOWN_VALUE
    input_display = _INTERACTIVE_VALUE if session.input is not None else _NONE_VALUE

    return (
        ("Implant", util.sanitize_terminal_text(meta.implant_name or _UNKNOWN_VALUE)),
        ("Transport", util.sanitize_terminal_text(meta.transport_name or _UNKNOWN_VALUE)),
        ("Target Runtime", util.sanitize_terminal_text(meta.target_runtime or _UNKNOWN_VALUE)),
        ("Launcher Kind", launcher_kind),
        ("State", util.sanitize_terminal_text(session.connection.state.value)),
        ("Started At", started_at.strftime(_TIMESTAMP_FORMAT)),
        ("Uptime", uptime),
        ("Input", input_display),
    )


def _collect_network_rows(session: contract.SessionContext, /) -> tuple[tuple[str, str], ...]:
    """Extract ordered network endpoint and timeout metadata pairs."""

    timeout = session.connection.timeout
    timeout_display = f"{timeout:g}s" if timeout is not None else _NONE_VALUE

    return (
        ("Listener", util.sanitize_terminal_text(session.metadata.listener_endpoint or _UNKNOWN_VALUE)),
        ("Local Address", util.sanitize_terminal_text(session.connection.local_address)),
        ("Remote Peer", util.sanitize_terminal_text(session.connection.peer_address)),
        ("Timeout", timeout_display),
    )


def _collect_connection_rows(session: contract.SessionContext, /) -> tuple[tuple[str, str], ...]:
    """Extract ordered renderer, asset directory, and protocol-specific connection metadata pairs."""

    base_rows: list[tuple[str, str]] = [
        ("Renderer", type(session.connection.renderer).__name__),
        ("Assets Dir", util.sanitize_terminal_text(str(session.implant.filesystem.assets))),
    ]

    if modules_summary := _summarize_available_modules(session.implant.filesystem.modules):
        base_rows.append(("Modules", modules_summary))

    for key, value in session.metadata.transport_metadata.items():
        base_rows.append((util.sanitize_terminal_text(key), util.sanitize_terminal_text(value)))

    for key, value in session.connection.metadata.items():
        base_rows.append((util.sanitize_terminal_text(key), util.sanitize_terminal_text(value)))

    return tuple(base_rows)


def _summarize_available_modules(modules_dir: Path, /) -> str | None:
    """Return a concise count and category summary of available modules, or None if absent."""

    if not modules_dir.is_dir():
        return None

    count = 0
    categories: set[str] = set()

    for item in modules_dir.rglob("*"):
        if not item.is_file():
            continue

        rel_path = item.relative_to(modules_dir)

        if any(part.startswith(".") or part in config.DEFAULT_COMPLETION_BLOCKED_NAMES for part in rel_path.parts):
            continue

        if any(item.name.endswith(ext) for ext in config.DEFAULT_COMPLETION_BLOCKED_EXTENSIONS):
            continue

        count += 1

        if len(rel_path.parts) > 1:
            categories.add(rel_path.parts[0])

    if count == 0:
        return None

    if categories:
        return f"{count} ({', '.join(sorted(categories))})"

    return str(count)
