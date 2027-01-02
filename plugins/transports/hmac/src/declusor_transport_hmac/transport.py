"""HMAC-SHA256 transport extension, runtime, and target-side initiator client connector."""

import json
import secrets
from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract, sdk, transport, util

from .layer import HmacRole, HmacTransport

_TEMPLATES = sdk.ConnectorTemplateStore(
    "declusor_transport_hmac",
    Path(__file__).resolve().parent / "templates",
    transport_name="hmac",
)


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
        """Initialize the HMAC transport runtime with validated configuration.

        Raises:
            TypeError: If ``transport_config`` is ``None``.
            ValueError: If ``role`` is unsupported or an explicit ``transport_key`` is empty.
        """

        if transport_config is None:
            raise TypeError("HmacTransportRuntime: 'transport_config' cannot be None.")

        if role not in ("initiator", "responder"):
            raise ValueError(f"Unsupported HMAC role: {role!r}.")

        self._config = transport_config
        self._role: HmacRole = role
        raw_key = transport_config.options.get("transport_key")
        self._key = util.validate_non_empty_key(raw_key, label="HMAC transport key") if raw_key is not None else secrets.token_bytes(32)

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

        if self._config.timeout is not None:
            base_transport.timeout = self._config.timeout

        return HmacTransport(base_transport, self._key, role=self._role)

    def render_client_connector(
        self,
        target_runtime: contract.TargetRuntimeId,
        /,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> str:
        """Render the target-side HMAC initiator client connector for ``target_runtime``."""

        effective_host = host if host is not None else self._config.effective_connect_host
        effective_port = port if port is not None else self._config.port
        validated_host = util.validate_host(effective_host, label="HMAC transport host")
        validated_port = util.validate_port(effective_port, label="HMAC transport port")

        return _TEMPLATES.render(
            target_runtime,
            host=json.dumps(validated_host),
            port=validated_port,
            key_hex=self._key.hex(),
            max_frame_size=config.DEFAULT_TRANSPORT_FRAME_SIZE,
            timeout=repr(self._config.timeout),
        )


class HmacTransportExtension(contract.ITransportExtension[HmacTransportConfig]):
    """Transport extension providing mutual HMAC-SHA256 authentication over TCP."""

    name = "hmac"
    """Unique transport identifier."""

    description = "Mutual HMAC-SHA256 authenticated and framed transport over TCP."
    """Human-readable transport description."""

    version = "0.3.1"
    """SemVer version string."""

    author = "Declusor Team"
    """Author identifier."""

    options_type = HmacTransportConfig
    """Parsed options schema type."""

    supported_runtimes: frozenset[str] = _TEMPLATES.supported_runtimes
    """Target runtimes derived directly from embedded connector templates."""

    supports_socket_upgrade: bool = False
    """Raw STAGED socket upgrade is disabled so pre-shared keys never travel in plaintext."""

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Register HMAC-specific CLI arguments."""

        parser.add_argument(
            "--transport-key",
            dest="transport_key",
            help="pre-shared key for HMAC-SHA256 transport authentication (default: random 32-byte session key)",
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

        try:
            util.validate_host(transport_config.host, label="HMAC transport host")
            util.validate_port(transport_config.port, label="HMAC transport port")

            key = transport_config.options.get("transport_key")
            if key is not None:
                util.validate_non_empty_key(key, label="HMAC transport key")
        except (TypeError, ValueError) as error:
            raise config.ParserError(str(error)) from error

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[HmacTransportConfig], /) -> contract.ITransportRuntime:
        """Build an ``HmacTransportRuntime`` configured as server responder."""

        return HmacTransportRuntime(transport_config, role="responder")
