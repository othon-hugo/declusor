"""Plain TCP transport extension, runtime, and target-side client connectors."""

import json
from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract, sdk, transport, util

_TEMPLATES = sdk.ConnectorTemplateStore(
    "declusor_transport_tcp",
    Path(__file__).resolve().parent / "templates",
    transport_name="tcp",
)


class TcpTransportConfig(contract.ParsedArguments, total=False):
    """Transport-specific configuration options for plain TCP."""


class TcpTransportRuntime(contract.ITransportRuntime):
    """Runtime for plain TCP connections."""

    def __init__(self, transport_config: contract.TransportConfig[TcpTransportConfig], /) -> None:
        """Initialize the TCP transport runtime with validated configuration.

        Raises:
            TypeError: If ``transport_config`` is ``None``.
        """

        if transport_config is None:
            raise TypeError("TcpTransportRuntime: 'transport_config' cannot be None.")

        self._config = transport_config

    def create_listener(self) -> contract.ITransportListener:
        """Create and bind a ``TcpListener`` on the configured host and port."""

        return transport.TcpListener(self._config.host, self._config.port)

    def wrap_transport(self, base_transport: contract.ITransport, /) -> contract.ITransport:
        """Return ``base_transport`` unchanged for plain TCP."""

        if base_transport is None:
            raise TypeError("TcpTransportRuntime.wrap_transport: 'base_transport' cannot be None.")

        if self._config.timeout is not None:
            base_transport.timeout = self._config.timeout

        return base_transport

    def render_client_connector(
        self,
        target_runtime: contract.TargetRuntimeId,
        /,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> str:
        """Render the target-side plain TCP client connector for ``target_runtime``."""

        effective_host = host if host is not None else self._config.effective_connect_host
        effective_port = port if port is not None else self._config.port
        validated_host = util.validate_host(effective_host, label="TCP transport host")
        validated_port = util.validate_port(effective_port, label="TCP transport port")

        if target_runtime == config.TargetRuntime.PYTHON.value:
            return _TEMPLATES.render(
                target_runtime,
                host=json.dumps(validated_host),
                port=validated_port,
                timeout=repr(self._config.timeout),
            )

        return _TEMPLATES.render(
            target_runtime,
            host=validated_host,
            port=validated_port,
        )


class TcpTransportExtension(contract.ITransportExtension[TcpTransportConfig]):
    """Transport extension providing plain bidirectional TCP streams."""

    name = "tcp"
    """Unique transport identifier."""

    description = "Plain bidirectional TCP byte-stream transport."
    """Human-readable transport description."""

    version = "0.3.1"
    """SemVer version string."""

    author = "Declusor Team"
    """Author identifier."""

    options_type = TcpTransportConfig
    """Parsed options schema type."""

    supported_runtimes: frozenset[str] = _TEMPLATES.supported_runtimes
    """Target runtimes derived directly from embedded connector templates."""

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

        try:
            util.validate_host(transport_config.host, label="TCP transport host")
            util.validate_port(transport_config.port, label="TCP transport port")
        except (TypeError, ValueError) as error:
            raise config.ParserError(str(error)) from error

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[TcpTransportConfig], /) -> contract.ITransportRuntime:
        """Build a ``TcpTransportRuntime`` from validated configuration."""

        return TcpTransportRuntime(transport_config)
