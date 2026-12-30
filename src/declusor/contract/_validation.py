"""Shared internal validation helpers for immutable domain configuration models."""

import ipaddress
import math
from typing import Final

from declusor import config

_ASCII_CONTROL_CHAR_LIMIT: Final[int] = 32
_ASCII_DEL_CHAR: Final[int] = 0x7F
_C1_CONTROL_CHAR_LIMIT: Final[int] = 0x9F
_FORBIDDEN_HOST_CHARS: Final[frozenset[str]] = frozenset("\"'$`\\;/&|<>(){}/![]")


def validate_host_literal(host: str, /, *, label: str) -> str:
    """Validate a host or IP literal using only stdlib primitives (keeps contract pure)."""

    if not isinstance(host, str) or not host.strip():
        raise ValueError(f"{label} must be a non-empty string.")

    cleaned = host.strip()

    if cleaned != host:
        raise ValueError(f"{label} must not contain leading or trailing whitespace.")

    if any(char.isspace() or ord(char) < _ASCII_CONTROL_CHAR_LIMIT or _ASCII_DEL_CHAR <= ord(char) <= _C1_CONTROL_CHAR_LIMIT for char in cleaned):
        raise ValueError(f"{label} cannot contain whitespace or control characters.")

    if any(char in _FORBIDDEN_HOST_CHARS for char in cleaned):
        raise ValueError(f"{label} contains forbidden characters.")

    if cleaned.startswith("-"):
        raise ValueError(f"{label} cannot start with '-'.")

    if ".." in cleaned:
        raise ValueError(f"{label} cannot contain consecutive dots.")

    if ":" in cleaned:
        try:
            ipaddress.ip_address(cleaned)
        except ValueError as error:
            raise ValueError(f"{label} is not a valid IPv6 literal: {cleaned!r}.") from error

    return cleaned


def validate_endpoint_fields(
    *,
    owner: str,
    kind: str,
    host: str,
    port: int,
    timeout: float | None,
    connect_host: str | None = None,
) -> None:
    """Validate common endpoint fields shared by ``ImplantConfig`` and ``TransportConfig``.

    Args:
        owner: Dataclass name prefixed to validation error messages.
        kind: Extension identifier string.
        host: Listener or target bind host address.
        port: TCP port integer within ``config.MIN_PORT..config.MAX_PORT``.
        timeout: Optional finite positive timeout in seconds.
        connect_host: Optional remote connect address embedded in client connectors.

    Raises:
        ValueError: If any field violates its domain invariant.
    """

    if not isinstance(kind, str) or not kind.strip() or kind != kind.strip():
        raise ValueError(f"{owner}.kind must be a non-empty string without surrounding whitespace.")

    validate_host_literal(host, label=f"{owner}.host")

    if connect_host is not None:
        validated_connect = validate_host_literal(connect_host, label=f"{owner}.connect_host")

        if validated_connect in config.WILDCARD_BIND_HOSTS:
            raise ValueError(f"{owner}.connect_host cannot be a wildcard address ({validated_connect!r}).")

    if isinstance(port, bool) or not isinstance(port, int) or not (config.MIN_PORT <= port <= config.MAX_PORT):
        raise ValueError(f"{owner}.port must be between {config.MIN_PORT} and {config.MAX_PORT}, got {port!r}.")

    if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0):
        raise ValueError(f"{owner}.timeout must be finite and positive, got {timeout}.")
