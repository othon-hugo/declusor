"""Synthetic drop-in transport fixture for core integration and E2E tests."""

from collections.abc import Mapping

from declusor import config, contract, testing


class SyntheticTransportOptions(contract.ParsedArguments, total=False):
    """Typed parsed options schema for SyntheticTransport."""

    synthetic_token: str | None
    """Optional synthetic transport token registered via CLI."""


class SyntheticTransport(contract.ITransportExtension[SyntheticTransportOptions]):
    """Minimal contract-compliant transport fixture decoupled from real transport packages."""

    name = "synthetic_transport"
    description = "Synthetic drop-in transport for core integration and E2E tests"
    version = "0.1.0"
    options_type = SyntheticTransportOptions
    supported_target_runtimes = frozenset({config.TargetRuntime.PYTHON.value, config.TargetRuntime.POSIX_SH.value})

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Register a synthetic transport-specific CLI option."""

        parser.add_argument(
            "--synthetic-token",
            dest="synthetic_token",
            help="optional token for synthetic drop-in transport",
            default=None,
            type=str,
        )

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> SyntheticTransportOptions:
        """Extract typed synthetic transport options."""

        token = raw.get("synthetic_token")
        if token is not None and not isinstance(token, str):
            raise config.ParserError(f"argument --synthetic-token: expected string, got {type(token).__name__}")
        return SyntheticTransportOptions(synthetic_token=token)

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: SyntheticTransportOptions,
        /,
        *,
        timeout: float | None = None,
    ) -> contract.TransportConfig[SyntheticTransportOptions]:
        """Construct a TransportConfig for the synthetic transport."""

        return contract.TransportConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            timeout=timeout,
        )

    @classmethod
    def validate(cls, transport_config: contract.TransportConfig[SyntheticTransportOptions], /) -> None:
        """Reject empty synthetic tokens when explicitly provided."""

        token = transport_config.options.get("synthetic_token")
        if token is not None and not token:
            raise config.ParserError("synthetic_token cannot be empty.")

    @classmethod
    def build_runtime(cls, transport_config: contract.TransportConfig[SyntheticTransportOptions], /) -> contract.ITransportRuntime:
        """Return a DummyTransportRuntime for the synthetic transport."""

        return testing.DummyTransportRuntime(transport_name=cls.name)
