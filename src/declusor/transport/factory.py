"""Factory for wrapping a base transport with a single configured transport layer."""

from declusor import config, contract

from .hmac_transport import HmacRole, HmacTransport
from .xor_transport import XorTransport


def wrap_transport(
    base_transport: contract.ITransport,
    layer: config.TransportLayer,
    /,
    *,
    key: bytes | None = None,
    hmac_role: HmacRole = "responder",
) -> contract.ITransport:
    """Wrap a base transport according to the selected transport layer protocol.

    Args:
        base_transport: Accepted physical transport channel to wrap.
        layer: Selected transport layer protocol (``tcp``, ``xor``, or ``hmac``).
        key: Optional pre-shared key bytes for ``XOR`` or ``HMAC``. When omitted,
            uses ``config.DEFAULT_XOR_KEY`` or ``config.DEFAULT_HMAC_KEY``.
        hmac_role: Handshake role used when ``layer`` is ``TransportLayer.HMAC``.

    Returns:
        The base transport itself for ``TCP``, or the wrapped ``ITransportLayer``.

    Raises:
        TypeError: If ``base_transport`` is ``None``.
        ValueError: If ``layer`` is unsupported or ``key`` is empty.
    """

    if base_transport is None:
        raise TypeError("wrap_transport: 'base_transport' cannot be None.")

    if key is not None and not key:
        raise ValueError("Transport key cannot be empty.")

    match layer:
        case config.TransportLayer.TCP:
            return base_transport
        case config.TransportLayer.XOR:
            active_key = key if key is not None else config.DEFAULT_XOR_KEY
            return XorTransport(base_transport, active_key)
        case config.TransportLayer.HMAC:
            active_key = key if key is not None else config.DEFAULT_HMAC_KEY
            return HmacTransport(base_transport, active_key, role=hmac_role)
        case _:
            raise ValueError(f"Unsupported transport layer: {layer!r}.")
