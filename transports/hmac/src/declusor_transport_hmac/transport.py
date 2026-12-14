"""HMAC-SHA256 transport extension, runtime, and target-side initiator client connector."""

import json
from collections.abc import Mapping

from declusor import config, contract, transport

from .layer import HmacRole, HmacTransport

_PYTHON_CONNECTOR_TEMPLATE = """import hashlib
import hmac
import os
import socket
import struct
_HMAC_MAX = {max_frame_size}
def _re(s, n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            return None
        b.extend(c)
    return bytes(b)
class _HmacChannel:
    _FH = struct.Struct(">8sQI")
    def __init__(self, s, k):
        if not k:
            raise ValueError("HMAC key cannot be empty")
        self._s = s
        self._k = k
        self._sc = 0
        self._rc = 0
        self._buf = bytearray()
    def _t(self, lbl, *ps):
        h = hmac.new(self._k, digestmod=hashlib.sha256)
        h.update(lbl)
        for p in ps:
            h.update(p)
        return h.digest()
    def establish(self):
        in_ = os.urandom(32)
        self._s.sendall(b"DECLHMAC1I" + in_)
        rs = _re(self._s, 74)
        if not rs or rs[:10] != b"DECLHMAC1R":
            raise ValueError("Invalid HMAC responder")
        rn = rs[10:42]
        tr = in_ + rn
        if not hmac.compare_digest(rs[42:], self._t(b"response", tr)):
            raise ValueError("HMAC responder auth failed")
        self._s.sendall(b"DECLHMAC1P" + self._t(b"proof", tr))
        ak = _re(self._s, 42)
        if ak != b"DECLHMAC1A" + self._t(b"ack", tr):
            raise ValueError("Invalid HMAC ack")
    def read_exact(self, n):
        while len(self._buf) < n:
            hd = _re(self._s, 20)
            if hd is None:
                return None
            mg, ct, ln = self._FH.unpack(hd)
            if mg != b"DHMACFR1" or ct != self._rc or ln > _HMAC_MAX:
                raise ValueError("Invalid HMAC frame")
            pl = _re(self._s, ln)
            tg = _re(self._s, 32)
            if pl is None or tg is None or not hmac.compare_digest(tg, self._t(b"responder-frame", hd, pl)):
                raise ValueError("HMAC auth failed")
            self._rc += 1
            self._buf.extend(pl)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out
    def write(self, d):
        if d:
            if len(d) > _HMAC_MAX:
                raise ValueError("HMAC frame exceeds max size")
            hd = self._FH.pack(b"DHMACFR1", self._sc, len(d))
            self._s.sendall(hd + d + self._t(b"initiator-frame", hd, d))
            self._sc += 1
    def close(self):
        self._s.close()
def _connect():
    s = socket.create_connection(({host}, {port}))
    c = _HmacChannel(s, bytes.fromhex("{key_hex}"))
    try:
        c.establish()
    except BaseException:
        c.close()
        raise
    return c
"""


class HmacTransportConfig(contract.ParsedArguments, total=False):
    """Transport-specific configuration options for HMAC authentication."""

    transport_key: str | None
    """Optional pre-shared HMAC key string."""


class HmacTransportRuntime(contract.ITransportRuntime):
    """Runtime for mutual HMAC-SHA256 authenticated transport over TCP."""

    def __init__(
        self,
        transport_config: contract.TransportConfig[HmacTransportConfig],
        /,
        *,
        role: HmacRole = "responder",
    ) -> None:
        """Initialize the HMAC transport runtime with validated configuration."""

        self._config = transport_config
        self._role: HmacRole = role
        raw_key = transport_config.options.get("transport_key")
        self._key = raw_key.encode("utf-8") if raw_key is not None else config.DEFAULT_HMAC_KEY

    @property
    def key(self) -> bytes:
        """Active pre-shared HMAC key bytes."""

        return self._key

    def create_listener(self) -> contract.ITransportListener:
        """Create and bind a ``TcpListener`` on the configured host and port."""

        return transport.TcpListener(self._config.host, self._config.port)

    def wrap_transport(self, base_transport: contract.ITransport, /) -> contract.ITransport:
        """Wrap ``base_transport`` in an ``HmacTransport`` authenticated layer."""

        if base_transport is None:
            raise TypeError("HmacTransportRuntime.wrap_transport: 'base_transport' cannot be None.")

        return HmacTransport(base_transport, self._key, role=self._role)

    def render_client_connector(self, target_runtime: str, /) -> str:
        """Render the target-side HMAC initiator client connector for ``target_runtime``."""

        if target_runtime == config.TargetRuntime.PYTHON.value:
            return _PYTHON_CONNECTOR_TEMPLATE.format(
                host=json.dumps(self._config.host),
                port=int(self._config.port),
                key_hex=self._key.hex(),
                max_frame_size=config.MAX_TLV_FRAME_SIZE,
            ).strip()

        raise config.TransportError(
            f"Transport 'hmac' does not support target runtime {target_runtime!r}.",
            transport_name="hmac",
        )


class HmacTransportExtension(contract.ITransportExtension[HmacTransportConfig]):
    """Transport extension providing mutual HMAC-SHA256 authentication over TCP."""

    name = "hmac"
    """Unique transport identifier."""

    description = "Mutual HMAC-SHA256 authenticated and framed transport over TCP."
    """Human-readable transport description."""

    version = "1.0.0"
    """SemVer version string."""

    author = "Declusor Team"
    """Author identifier."""

    options_type = HmacTransportConfig
    """Parsed options schema type."""

    supported_target_runtimes: frozenset[str] = frozenset({config.TargetRuntime.PYTHON.value})
    """Target runtimes supported by HMAC connectors."""

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Register HMAC-specific CLI arguments."""

        parser.add_argument(
            "--transport-key",
            dest="transport_key",
            help="pre-shared key for HMAC-SHA256 transport authentication",
            default=None,
            type=str,
        )

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> HmacTransportConfig:
        """Extract typed HMAC options from raw CLI arguments."""

        raw_key = raw.get("transport_key")

        if raw_key is not None and not isinstance(raw_key, str):
            raise config.ParserError(f"argument --transport-key: expected string, got {type(raw_key).__name__}")

        return HmacTransportConfig(transport_key=raw_key)

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: HmacTransportConfig,
        /,
        *,
        timeout: float | None = None,
    ) -> contract.TransportConfig[HmacTransportConfig]:
        """Build an immutable HMAC transport configuration."""

        return contract.TransportConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            timeout=timeout,
        )

    @classmethod
    def validate(cls, transport_config: contract.TransportConfig[HmacTransportConfig], /) -> None:
        """Validate HMAC transport configuration invariants."""

        if not transport_config.host or not transport_config.host.strip():
            raise config.ParserError("HMAC transport host cannot be empty.")

        if not config.MIN_PORT <= transport_config.port <= config.MAX_PORT:
            raise config.ParserError(f"HMAC transport port must be between {config.MIN_PORT} and {config.MAX_PORT}.")

        key = transport_config.options.get("transport_key")
        if key is not None and not key:
            raise config.ParserError("HMAC transport key cannot be empty.")

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[HmacTransportConfig], /) -> contract.ITransportRuntime:
        """Build an ``HmacTransportRuntime`` configured as server responder."""

        return HmacTransportRuntime(transport_config, role="responder")
