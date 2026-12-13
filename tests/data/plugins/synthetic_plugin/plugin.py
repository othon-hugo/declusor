"""Synthetic drop-in plugin fixture for core integration and E2E tests."""

from collections.abc import Mapping

from declusor import config, contract, core, testing


class SyntheticPluginOptions(contract.ParsedArguments, total=False):
    """Empty parsed options schema for SyntheticPlugin."""


class SyntheticPlugin(contract.IPluginExtension[SyntheticPluginOptions]):
    """Minimal contract-compliant plugin fixture decoupled from real plugin packages."""

    name = "synthetic_plugin"
    description = "Synthetic drop-in plugin for core integration and E2E tests"
    version = "0.1.0"
    options_type = SyntheticPluginOptions
    routes = core.OFFICIAL_ROUTES
    supported_launcher_kinds = frozenset({config.LauncherKind.STAGED, config.LauncherKind.STAGELESS})

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        """Accept default CLI arguments without registering extra options."""

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> SyntheticPluginOptions:
        """Return empty typed plugin options."""

        return SyntheticPluginOptions()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: SyntheticPluginOptions,
        /,
        filesystem: contract.PluginFilesystem | None = None,
        mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    ) -> contract.PluginConfig[SyntheticPluginOptions]:
        """Construct a PluginConfig backed by a dummy filesystem."""

        return contract.PluginConfig(
            kind=cls.name,
            host=host,
            port=port,
            options=options,
            options_type=cls.options_type,
            filesystem=filesystem or testing.create_dummy_filesystem(),
            mode=mode,
        )

    @classmethod
    def validate(cls, plugin_config: contract.PluginConfig[SyntheticPluginOptions], /) -> None:
        """Accept any valid PluginConfig."""

    @classmethod
    def build_runtime(cls, plugin_config: contract.PluginConfig[SyntheticPluginOptions], /) -> contract.IPluginRuntime:
        """Return a DummyPluginRuntime matching the requested launcher kind."""

        return testing.DummyPluginRuntime(launcher_kind=plugin_config.launcher_kind)
