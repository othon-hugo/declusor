"""HMAC-SHA256 transport extension, runtime, and target-side initiator client connector."""

import functools
import importlib.resources
import json
from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract, transport

from .layer import HmacRole, HmacTransport


@functools.cache
def _load_template(filename: str) -> str:
    """Load an embedded connector template from this package's ``templates/`` directory."""

    template_path = Path(__file__).resolve().parent / "templates" / filename
    if template_path.is_file():
        return template_path.read_text(encoding="utf-8")

    return importlib.resources.files("declusor_transport_hmac").joinpath("templates", filename).read_text(encoding="utf-8")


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
            return (
                _load_template("python_connector.py.tmpl")
                .format(
                    host=json.dumps(self._config.host),
                    port=int(self._config.port),
                    key_hex=self._key.hex(),
                    max_frame_size=config.MAX_TLV_FRAME_SIZE,
                )
                .strip()
            )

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
