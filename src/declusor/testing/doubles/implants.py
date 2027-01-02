"""Dummy implant implementation conforming to IImplantExtension."""

from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract, sdk

from .connection import DummyConnection
from .filestore import DummyImplantFileStore


class DummyImplantConfig(contract.ParsedArguments, total=False):
    """Configuration options for DummyImplant."""


_DEFAULT_CLIENT_SCRIPT = "#!/bin/sh\necho dummy"


class DummyImplantRuntime(contract.IImplantRuntime):
    """Fully-typed client runtime producing configured connections and scripts."""

    def __init__(
        self,
        file_store: contract.IImplantProcessor | None = None,
        client_script: str = _DEFAULT_CLIENT_SCRIPT,
        connection_to_return: contract.IConnection | None = None,
        launcher_delivery: contract.LauncherDelivery | None = None,
        launcher_kind: config.LauncherKind = config.DEFAULT_LAUNCHER_KIND,
        client_connector: str = "",
        timeout: float | None = None,
    ) -> None:
        """Initialize implant runtime double with mock processor and launcher delivery."""

        self._file_store: contract.IImplantProcessor = file_store or DummyImplantFileStore()
        effective_script = f"{client_script}\n{client_connector}" if client_connector and client_script == _DEFAULT_CLIENT_SCRIPT else client_script
        script_bytes = effective_script.encode("utf-8")
        self._launcher_delivery = launcher_delivery or contract.LauncherDelivery(script=script_bytes, kind=launcher_kind)
        self.client_connector: str = client_connector
        self._timeout: float | None = timeout
        self.connection_to_return: contract.IConnection | None = connection_to_return
        self.created_connections: list[contract.IConnection] = []
        self.received_transports: list[contract.ITransport] = []

    @property
    def processor(self) -> contract.IImplantProcessor:
        """Return the implant processor double."""

        return self._file_store

    @property
    def launcher(self) -> contract.LauncherDelivery:
        """Return the launcher delivery double."""

        return self._launcher_delivery

    def bootstrap_stage1(self, raw_transport: contract.ITransport, /) -> None:
        """Write the configured client connector over ``raw_transport`` during STAGED bootstrap."""

        if self._launcher_delivery.kind is config.LauncherKind.STAGED and self.client_connector:
            raw_transport.write(self.client_connector.encode("utf-8"))

    def create_connection(self, transport: contract.ITransport, /) -> contract.IConnection:
        """Return configured connection or new DummyConnection instance."""

        self.received_transports.append(transport)
        conn = self.connection_to_return or DummyConnection(transport=transport, timeout=self._timeout)
        self.created_connections.append(conn)

        return conn


class DummyImplant(contract.IImplantExtension[DummyImplantConfig]):
    """Fully-typed implant implementing the IImplantExtension extension point."""

    name: str = "dummy"
    """Unique test implant identifier."""

    description: str = "Dummy client implant for unit tests"
    """Human-readable description string."""

    version: str = "1.0.0"
    """SemVer version string."""

    author: str = "Test Suite"
    """Author name string."""

    target_runtime: str = config.TargetRuntime.PYTHON.value
    """Target runtime environment identifier."""

    options_type = DummyImplantConfig
    """Parsed options schema type."""

    routes = sdk.OFFICIAL_ROUTES
    """Registered route mappings."""

    supported_launcher_kinds: frozenset[config.LauncherKind] = frozenset({config.LauncherKind.STAGED, config.LauncherKind.STAGELESS})
    """Set of supported launcher kinds."""

    supported_transports: frozenset[str] | None = None
    """Optional explicit transport allowlist."""

    configured_parsers: list[contract.IArgumentParser] = []
    """Record of parsers passed to configure_parser."""

    received_client_connectors: list[str] = []
    """Record of client connectors passed to build_runtime."""

    runtime_instance: contract.IImplantRuntime | None = None
    """Configured runtime instance returned by build_runtime."""

    validation_error: BaseException | None = None
    """Configured exception raised by validate."""

    def __init_subclass__(cls, **kwargs: object) -> None:
        """Isolate mutable class-level tracking state for every subclass."""

        super().__init_subclass__(**kwargs)
        cls.configured_parsers = []
        cls.received_client_connectors = []
        cls.runtime_instance = None
        cls.validation_error = None

    @classmethod
    def reset(cls) -> None:
        """Reset static test tracking state."""

        cls.configured_parsers.clear()
        cls.received_client_connectors.clear()
        cls.runtime_instance = None
        cls.validation_error = None

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Record parser configuration call."""

        cls.configured_parsers.append(parser)

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> DummyImplantConfig:
        """Return dummy options instance."""

        return DummyImplantConfig()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: DummyImplantConfig,
        /,
        filesystem: contract.ImplantFilesystem | None = None,
        mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    ) -> contract.ImplantConfig[DummyImplantConfig]:
        """Build implant configuration instance."""

        dummy_fs = contract.ImplantFilesystem(
            root=Path("."),
            assets=Path("."),
            launchers=Path("."),
            modules=Path("."),
            libraries=Path("."),
        )

        return contract.ImplantConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            filesystem=filesystem or dummy_fs,
            mode=mode,
        )

    @classmethod
    def validate(cls, implant_config: contract.ImplantConfig[DummyImplantConfig], /) -> None:
        """Execute validation barrier, raising configured error if set."""

        if cls.validation_error is not None:
            raise cls.validation_error

    @classmethod
    def build_runtime(
        cls,
        implant_config: contract.ImplantConfig[DummyImplantConfig],
        /,
        *,
        client_connector: str = "",
    ) -> contract.IImplantRuntime:
        """Build configured runtime instance double."""

        cls.received_client_connectors.append(client_connector)

        return cls.runtime_instance or DummyImplantRuntime(
            launcher_kind=implant_config.launcher_kind,
            client_connector=client_connector,
            timeout=implant_config.timeout,
        )
