"""Plain TCP transport extension, runtime, and target-side client connectors."""

import json
from collections.abc import Mapping

from declusor import config, contract, transport

_PYTHON_CONNECTOR_TEMPLATE = """import socket
def _re(s, n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            return None
        b.extend(c)
    return bytes(b)
class _TcpChannel:
    def __init__(self, s):
        self._s = s
    def read_exact(self, n):
        return _re(self._s, n)
    def write(self, d):
        if d:
            self._s.sendall(d)
    def close(self):
        self._s.close()
def _connect():
    return _TcpChannel(socket.create_connection(({host}, {port})))
"""


class TcpTransportConfig(contract.ParsedArguments, total=False):
    """Transport-specific configuration options for plain TCP."""


class TcpTransportRuntime(contract.ITransportRuntime):
    """Runtime for plain TCP connections."""

    def __init__(self, transport_config: contract.TransportConfig[TcpTransportConfig], /) -> None:
        """Initialize the TCP transport runtime with validated configuration."""

        self._config = transport_config

    def create_listener(self) -> contract.ITransportListener:
        """Create and bind a ``TcpListener`` on the configured host and port."""

        return transport.TcpListener(self._config.host, self._config.port)

    def wrap_transport(self, base_transport: contract.ITransport, /) -> contract.ITransport:
        """Return ``base_transport`` unchanged for plain TCP."""

        if base_transport is None:
            raise TypeError("TcpTransportRuntime.wrap_transport: 'base_transport' cannot be None.")

        return base_transport

    def render_client_connector(self, target_runtime: str, /) -> str:
        """Render the target-side plain TCP client connector for ``target_runtime``."""

        if target_runtime == config.TargetRuntime.PYTHON.value:
            return _PYTHON_CONNECTOR_TEMPLATE.format(
                host=json.dumps(self._config.host),
                port=int(self._config.port),
            ).strip()

        if target_runtime == config.TargetRuntime.POSIX_SH.value:
            return f'exec 3<>"/dev/tcp/{self._config.host}/{int(self._config.port)}" || exit 1'

        raise config.TransportError(
            f"Transport 'tcp' does not support target runtime {target_runtime!r}.",
            transport_name="tcp",
        )


class TcpTransportExtension(contract.ITransportExtension[TcpTransportConfig]):
    """Transport extension providing plain bidirectional TCP streams."""

    name = "tcp"
    """Unique transport identifier."""

    description = "Plain bidirectional TCP byte-stream transport."
    """Human-readable transport description."""

    version = "1.0.0"
    """SemVer version string."""

    author = "Declusor Team"
    """Author identifier."""

    options_type = TcpTransportConfig
    """Parsed options schema type."""

    supported_target_runtimes: frozenset[str] = frozenset(
        {
            config.TargetRuntime.PYTHON.value,
            config.TargetRuntime.POSIX_SH.value,
        }
    )
    """Target runtimes supported by plain TCP connectors."""

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Register TCP-specific CLI arguments (none required)."""

        return None

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> TcpTransportConfig:
        """Extract typed TCP options from raw CLI arguments."""

        return TcpTransportConfig()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: TcpTransportConfig,
        /,
        *,
        timeout: float | None = None,
    ) -> contract.TransportConfig[TcpTransportConfig]:
        """Build an immutable TCP transport configuration."""

        return contract.TransportConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            timeout=timeout,
        )

    @classmethod
    def validate(cls, transport_config: contract.TransportConfig[TcpTransportConfig], /) -> None:
        """Validate TCP transport configuration invariants."""

        if not transport_config.host or not transport_config.host.strip():
            raise config.ParserError("TCP transport host cannot be empty.")

        if not config.MIN_PORT <= transport_config.port <= config.MAX_PORT:
            raise config.ParserError(f"TCP transport port must be between {config.MIN_PORT} and {config.MAX_PORT}.")

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[TcpTransportConfig], /) -> contract.ITransportRuntime:
        """Build a ``TcpTransportRuntime`` from validated configuration."""

        return TcpTransportRuntime(transport_config)
