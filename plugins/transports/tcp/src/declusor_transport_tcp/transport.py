"""Plain TCP transport extension, runtime, and target-side client connectors."""

import functools
import importlib.resources
import json
from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract, transport


@functools.cache
def _load_template(filename: str) -> str:
    """Load an embedded connector template from this package's ``templates/`` directory."""

    template_path = Path(__file__).resolve().parent / "templates" / filename
    if template_path.is_file():
        return template_path.read_text(encoding="utf-8")

    return importlib.resources.files("declusor_transport_tcp").joinpath("templates", filename).read_text(encoding="utf-8")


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
            return (
                _load_template("python_connector.py.tmpl")
                .format(
                    host=json.dumps(self._config.host),
                    port=int(self._config.port),
                )
                .strip()
            )

        if target_runtime == config.TargetRuntime.POSIX_SH.value:
            return (
                _load_template("posix_sh_connector.sh.tmpl")
                .format(
                    host=self._config.host,
                    port=int(self._config.port),
                )
                .strip()
            )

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
