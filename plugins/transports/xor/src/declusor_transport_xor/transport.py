"""XOR transport extension, runtime, and target-side client connector."""

import json
from collections.abc import Mapping

from declusor import config, contract, transport

from .layer import XorTransport

_PYTHON_CONNECTOR_TEMPLATE = """import socket
def _re(s, n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            return None
        b.extend(c)
    return bytes(b)
class _XorChannel:
    def __init__(self, s, k):
        if not k:
            raise ValueError("XOR key cannot be empty")
        self._s = s
        self._k = k
        self._r = 0
        self._w = 0
    def _x(self, d, o):
        kl = len(self._k)
        return bytes(b ^ self._k[(o + i) % kl] for i, b in enumerate(d))
    def read_exact(self, n):
        d = _re(self._s, n)
        if d is None:
            return None
        out = self._x(d, self._r)
        self._r = (self._r + len(d)) % len(self._k)
        return out
    def write(self, d):
        if d:
            self._s.sendall(self._x(d, self._w))
            self._w = (self._w + len(d)) % len(self._k)
    def close(self):
        self._s.close()
def _connect():
    return _XorChannel(socket.create_connection(({host}, {port})), bytes.fromhex("{key_hex}"))
"""


class XorTransportConfig(contract.ParsedArguments, total=False):
    """Transport-specific configuration options for XOR obfuscation."""

    transport_key: str | None
    """Optional pre-shared XOR key string."""


class XorTransportRuntime(contract.ITransportRuntime):
    """Runtime for repeating-key XOR stream obfuscation over TCP."""

    def __init__(self, transport_config: contract.TransportConfig[XorTransportConfig], /) -> None:
        """Initialize the XOR transport runtime with validated configuration."""

        self._config = transport_config
        raw_key = transport_config.options.get("transport_key")
        self._key = raw_key.encode("utf-8") if raw_key is not None else config.DEFAULT_XOR_KEY

    @property
    def key(self) -> bytes:
        """Active repeating XOR key bytes."""

        return self._key

    def create_listener(self) -> contract.ITransportListener:
        """Create and bind a ``TcpListener`` on the configured host and port."""

        return transport.TcpListener(self._config.host, self._config.port)

    def wrap_transport(self, base_transport: contract.ITransport, /) -> contract.ITransport:
        """Wrap ``base_transport`` in an ``XorTransport`` stream cipher."""

        if base_transport is None:
            raise TypeError("XorTransportRuntime.wrap_transport: 'base_transport' cannot be None.")

        return XorTransport(base_transport, self._key)

    def render_client_connector(self, target_runtime: str, /) -> str:
        """Render the target-side XOR client connector for ``target_runtime``."""

        if target_runtime == config.TargetRuntime.PYTHON.value:
            return _PYTHON_CONNECTOR_TEMPLATE.format(
                host=json.dumps(self._config.host),
                port=int(self._config.port),
                key_hex=self._key.hex(),
            ).strip()

        raise config.TransportError(
            f"Transport 'xor' does not support target runtime {target_runtime!r}.",
            transport_name="xor",
        )


class XorTransportExtension(contract.ITransportExtension[XorTransportConfig]):
    """Transport extension providing repeating-key XOR obfuscation over TCP."""

    name = "xor"
    """Unique transport identifier."""

    description = "Symmetric repeating-key XOR stream obfuscation over TCP."
    """Human-readable transport description."""

    version = "1.0.0"
    """SemVer version string."""

    author = "Declusor Team"
    """Author identifier."""

    options_type = XorTransportConfig
    """Parsed options schema type."""

    supported_target_runtimes: frozenset[str] = frozenset({config.TargetRuntime.PYTHON.value})
    """Target runtimes supported by XOR connectors."""

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Register XOR-specific CLI arguments."""

        parser.add_argument(
            "--transport-key",
            dest="transport_key",
            help="pre-shared key for XOR transport obfuscation",
            default=None,
            type=str,
        )

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> XorTransportConfig:
        """Extract typed XOR options from raw CLI arguments."""

        raw_key = raw.get("transport_key")

        if raw_key is not None and not isinstance(raw_key, str):
            raise config.ParserError(f"argument --transport-key: expected string, got {type(raw_key).__name__}")

        return XorTransportConfig(transport_key=raw_key)

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: XorTransportConfig,
        /,
        *,
        timeout: float | None = None,
    ) -> contract.TransportConfig[XorTransportConfig]:
        """Build an immutable XOR transport configuration."""

        return contract.TransportConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            timeout=timeout,
        )

    @classmethod
    def validate(cls, transport_config: contract.TransportConfig[XorTransportConfig], /) -> None:
        """Validate XOR transport configuration invariants."""

        if not transport_config.host or not transport_config.host.strip():
            raise config.ParserError("XOR transport host cannot be empty.")

        if not config.MIN_PORT <= transport_config.port <= config.MAX_PORT:
            raise config.ParserError(f"XOR transport port must be between {config.MIN_PORT} and {config.MAX_PORT}.")

        key = transport_config.options.get("transport_key")
        if key is not None and not key:
            raise config.ParserError("XOR transport key cannot be empty.")

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[XorTransportConfig], /) -> contract.ITransportRuntime:
        """Build an ``XorTransportRuntime`` from validated configuration."""

        return XorTransportRuntime(transport_config)
