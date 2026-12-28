"""Shared internal validation helpers for immutable domain configuration models."""

import math

from declusor import config


def validate_endpoint_fields(
    *,
    owner: str,
    kind: str,
    host: str,
    port: int,
    timeout: float | None,
) -> None:
    """Validate common endpoint fields shared by ``ImplantConfig`` and ``TransportConfig``.

    Args:
        owner: Dataclass name prefixed to validation error messages.
        kind: Extension identifier string.
        host: Listener or target host address.
        port: TCP port integer within ``config.MIN_PORT..config.MAX_PORT``.
        timeout: Optional finite non-negative timeout in seconds.

    Raises:
        ValueError: If any field violates its domain invariant.
    """

    if not isinstance(kind, str) or not kind.strip():
        raise ValueError(f"{owner}.kind must be a non-empty string.")

    if not isinstance(host, str) or not host.strip():
        raise ValueError(f"{owner}.host must be a non-empty string.")

    if isinstance(port, bool) or not isinstance(port, int) or not (config.MIN_PORT <= port <= config.MAX_PORT):
        raise ValueError(f"{owner}.port must be between {config.MIN_PORT} and {config.MAX_PORT}, got {port!r}.")

    if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0):
        raise ValueError(f"{owner}.timeout must be finite and non-negative, got {timeout}.")
