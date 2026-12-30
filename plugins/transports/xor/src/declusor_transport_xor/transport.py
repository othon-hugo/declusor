"""XOR transport extension, runtime, and target-side client connector."""

import json
import secrets
from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract, sdk, transport, util

from .layer import XorRole, XorTransport

_TEMPLATES = sdk.ConnectorTemplateStore(
    "declusor_transport_xor",
    Path(__file__).resolve().parent / "templates",
    transport_name="xor",
)


class XorTransportConfig(contract.ParsedArguments, total=False):
    """Transport-specific configuration options for XOR obfuscation."""

    transport_key: str | None
    """Optional pre-shared XOR key string."""


class XorTransportRuntime(contract.ITransportRuntime):
    """Runtime for directional SHA-256 keyed XOR stream obfuscation over TCP."""

    def __init__(
        self,
        transport_config: contract.TransportConfig[XorTransportConfig],
        /,
        *,
        role: XorRole = "responder",
    ) -> None:
        """Initialize the XOR transport runtime with validated configuration.

        Raises:
            TypeError: If ``transport_config`` is ``None``.
            ValueError: If ``role`` is unsupported or an explicit ``transport_key`` is empty.
        """

        if transport_config is None:
            raise TypeError("XorTransportRuntime: 'transport_config' cannot be None.")

        if role not in ("initiator", "responder"):
            raise ValueError(f"Unsupported XOR role: {role!r}.")

        self._config = transport_config
        self._role: XorRole = role
        raw_key = transport_config.options.get("transport_key")
        self._key = util.validate_non_empty_key(raw_key, label="XOR transport key") if raw_key is not None else secrets.token_bytes(32)

    @property
    def key(self) -> bytes:
        """Active pre-shared XOR key bytes."""

        return self._key

    def create_listener(self) -> contract.ITransportListener:
        """Create and bind a ``TcpListener`` on the configured host and port."""

        return transport.TcpListener(self._config.host, self._config.port)

    def wrap_transport(self, base_transport: contract.ITransport, /) -> contract.ITransport:
        """Wrap ``base_transport`` in an ``XorTransport`` stream cipher."""

        if base_transport is None:
            raise TypeError("XorTransportRuntime.wrap_transport: 'base_transport' cannot be None.")

        if self._config.timeout is not None:
            base_transport.timeout = self._config.timeout

        return XorTransport(base_transport, self._key, role=self._role)

    def render_client_connector(
        self,
        target_runtime: contract.TargetRuntimeId,
        /,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> str:
        """Render the target-side XOR client connector for ``target_runtime``."""

        effective_host = host if host is not None else self._config.effective_connect_host
        effective_port = port if port is not None else self._config.port
        validated_host = util.validate_host(effective_host, label="XOR transport host")
        validated_port = util.validate_port(effective_port, label="XOR transport port")

        return _TEMPLATES.render(
            target_runtime,
            host=json.dumps(validated_host),
            port=validated_port,
            key_hex=self._key.hex(),
            timeout=repr(self._config.timeout),
        )


class XorTransportExtension(contract.ITransportExtension[XorTransportConfig]):
    """Transport extension providing directional SHA-256 keyed XOR obfuscation over TCP."""

    name = "xor"
    """Unique transport identifier."""

    description = "Directional SHA-256 keyed XOR stream obfuscation over TCP."
    """Human-readable transport description."""

    version = "1.0.0"
    """SemVer version string."""

    author = "Declusor Team"
    """Author identifier."""

    options_type = XorTransportConfig
    """Parsed options schema type."""

    supported_runtimes: frozenset[str] = _TEMPLATES.supported_runtimes
    """Target runtimes derived directly from embedded connector templates."""

    supports_socket_upgrade: bool = False
    """Raw STAGED socket upgrade is disabled so pre-shared keys never travel in plaintext."""

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Register XOR-specific CLI arguments."""

        parser.add_argument(
            "--transport-key",
            dest="transport_key",
            help="pre-shared key for XOR transport obfuscation (default: random 32-byte session key)",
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

        try:
            util.validate_host(transport_config.host, label="XOR transport host")
            util.validate_port(transport_config.port, label="XOR transport port")

            key = transport_config.options.get("transport_key")
            if key is not None:
                util.validate_non_empty_key(key, label="XOR transport key")
        except (TypeError, ValueError) as error:
            raise config.ParserError(str(error)) from error

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[XorTransportConfig], /) -> contract.ITransportRuntime:
        """Build an ``XorTransportRuntime`` from validated configuration."""

        return XorTransportRuntime(transport_config)
