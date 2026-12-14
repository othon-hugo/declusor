"""Synthetic drop-in implant fixture for core integration and E2E tests."""

from collections.abc import Mapping

from declusor import config, contract, core, testing


class SyntheticImplantOptions(contract.ParsedArguments, total=False):
    """Empty parsed options schema for SyntheticImplant."""


class SyntheticImplant(contract.IImplantExtension[SyntheticImplantOptions]):
    """Minimal contract-compliant implant fixture decoupled from real implant packages."""

    name = "synthetic_implant"
    description = "Synthetic drop-in implant for core integration and E2E tests"
    version = "0.1.0"
    target_runtime = config.TargetRuntime.PYTHON.value
    options_type = SyntheticImplantOptions
    routes = core.OFFICIAL_ROUTES
    supported_launcher_kinds = frozenset({config.LauncherKind.STAGED, config.LauncherKind.STAGELESS})

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Accept default CLI arguments without registering extra options."""

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> SyntheticImplantOptions:
        """Return empty typed implant options."""

        return SyntheticImplantOptions()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: SyntheticImplantOptions,
        /,
        filesystem: contract.ImplantFilesystem | None = None,
        mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    ) -> contract.ImplantConfig[SyntheticImplantOptions]:
        """Construct an ImplantConfig backed by a dummy filesystem."""

        return contract.ImplantConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            filesystem=filesystem or testing.create_dummy_filesystem(),
            mode=mode,
        )

    @classmethod
    def validate(cls, implant_config: contract.ImplantConfig[SyntheticImplantOptions], /) -> None:
        """Accept any valid ImplantConfig."""

    @classmethod
    def build_runtime(
        cls,
        implant_config: contract.ImplantConfig[SyntheticImplantOptions],
        /,
        *,
        client_connector: str = "",
    ) -> contract.IImplantRuntime:
        """Return a DummyImplantRuntime matching the requested launcher kind."""

        return testing.DummyImplantRuntime(
            launcher_kind=implant_config.launcher_kind,
            client_connector=client_connector,
        )
