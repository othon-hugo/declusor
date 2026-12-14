"""Reusable pure formatting utilities for key-value tables, titled sections, durations, and endpoints."""

from collections.abc import Sequence
from typing import Final

_SECONDS_PER_MINUTE: Final[int] = 60
_SECONDS_PER_HOUR: Final[int] = 3600
_SECONDS_PER_DAY: Final[int] = 86400
_DEFAULT_SEPARATOR: Final[str] = " : "
_DEFAULT_UNDERLINE_CHAR: Final[str] = "-"
_DEFAULT_ENDPOINT_FALLBACK: Final[str] = "unknown"


def format_key_value_lines(
    rows: Sequence[tuple[str, str]],
    /,
    *,
    separator: str = _DEFAULT_SEPARATOR,
) -> list[str]:
    """Align key-value pairs into padded lines, omitting the separator when a value is empty."""

    if not rows:
        return []

    key_width = max(len(key) for key, _ in rows)

    return [f"{key:<{key_width}}{separator}{value}" if value else key for key, value in rows]


def format_titled_section(
    title: str,
    rows: Sequence[tuple[str, str]],
    /,
    *,
    separator: str = _DEFAULT_SEPARATOR,
    underline_char: str = _DEFAULT_UNDERLINE_CHAR,
) -> str:
    """Render an underlined section heading followed by aligned key-value rows."""

    if not rows:
        return ""

    underline = underline_char * len(title)
    body_lines = format_key_value_lines(rows, separator=separator)

    return "\n".join([title, underline, *body_lines])


def format_sections(
    sections: Sequence[tuple[str, Sequence[tuple[str, str]]]],
    /,
    *,
    separator: str = _DEFAULT_SEPARATOR,
    underline_char: str = _DEFAULT_UNDERLINE_CHAR,
) -> str:
    """Format multiple titled sections separated by blank lines, skipping empty sections."""

    rendered = [
        section_text
        for title, rows in sections
        if (section_text := format_titled_section(title, rows, separator=separator, underline_char=underline_char))
    ]

    return "\n\n".join(rendered)


def format_duration(seconds: float, /) -> str:
    """Format a non-negative duration in seconds as ``HH:MM:SS`` or ``Dd HH:MM:SS``."""

    total_seconds = max(0, int(seconds))
    days, remainder = divmod(total_seconds, _SECONDS_PER_DAY)
    hours, remainder = divmod(remainder, _SECONDS_PER_HOUR)
    minutes, secs = divmod(remainder, _SECONDS_PER_MINUTE)

    clock = f"{hours:02d}:{minutes:02d}:{secs:02d}"

    return f"{days}d {clock}" if days > 0 else clock


def format_endpoint(address: object, /, *, fallback: str = _DEFAULT_ENDPOINT_FALLBACK) -> str:
    """Format a socket address tuple into ``host:port`` (or ``[ipv6]:port``) with safe fallback."""

    match address:
        case (host, port, *_):
            host_str = str(host)
            formatted_host = f"[{host_str}]" if ":" in host_str and not host_str.startswith("[") else host_str
            return f"{formatted_host}:{port}"
        case None:
            return fallback
        case _:
            text = str(address).strip()
            return text or fallback
