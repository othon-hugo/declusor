"""Unit tests for ImplantRegistry in declusor.core.plugin."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from declusor import config, contract, core, testing


class _FirstSampleConfig(contract.ParsedArguments, total=False):
    pass


class _FirstSamplePlugin(contract.IImplantExtension[_FirstSampleConfig]):
    name = "alpha_plugin"
    description = "Alpha plugin for unit tests"
    target_runtime = config.TargetRuntime.PYTHON.value
    options_type = _FirstSampleConfig
    routes = {}

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        pass

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> _FirstSampleConfig:
        return _FirstSampleConfig()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: _FirstSampleConfig,
        /,
        filesystem: contract.ImplantFilesystem | None = None,
        mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    ) -> contract.ImplantConfig[_FirstSampleConfig]:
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
    def validate(cls, plugin_config: contract.ImplantConfig[_FirstSampleConfig], /) -> None:
        pass

    @classmethod
    def build_runtime(cls, implant_config: contract.ImplantConfig[_FirstSampleConfig], /, *, client_connector: str = "") -> contract.IImplantRuntime:
        return testing.DummyImplantRuntime()


class _SecondSampleConfig(contract.ParsedArguments, total=False):
    pass


class _SecondSamplePlugin(contract.IImplantExtension[_SecondSampleConfig]):
    name = "beta_plugin"
    description = "Beta plugin for unit tests"
    target_runtime = config.TargetRuntime.PYTHON.value
    options_type = _SecondSampleConfig
    routes = {}

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        pass

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> _SecondSampleConfig:
        return _SecondSampleConfig()

    @classmethod
    def build_config(
        cls,
        host: str,
        port: int,
        options: _SecondSampleConfig,
        /,
        filesystem: contract.ImplantFilesystem | None = None,
        mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    ) -> contract.ImplantConfig[_SecondSampleConfig]:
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
    def validate(cls, plugin_config: contract.ImplantConfig[_SecondSampleConfig], /) -> None:
        pass

    @classmethod
    def build_runtime(cls, implant_config: contract.ImplantConfig[_SecondSampleConfig], /, *, client_connector: str = "") -> contract.IImplantRuntime:
        return testing.DummyImplantRuntime()


class TestImplantRegistry:
    """Tests verifying registration and lookup invariants on ImplantRegistry."""

    def test_plugin_registry__register_and_get__stores_and_retrieves_registered_plugin(self) -> None:
        """Registering a plugin allows retrieving it by its unique name identifier."""

        registry = core.ImplantRegistry()

        registry.register(_FirstSamplePlugin)

        assert registry.get("alpha_plugin") is _FirstSamplePlugin

    def test_plugin_registry__register_duplicate_name__raises_value_error(self) -> None:
        """Registering a duplicate plugin name raises ValueError."""

        registry = core.ImplantRegistry()
        registry.register(_FirstSamplePlugin)

        with pytest.raises(ValueError, match="Implant already registered: alpha_plugin"):
            registry.register(_FirstSamplePlugin)

    def test_plugin_registry__get_unregistered_name__raises_plugin_not_found_error_with_available_implants(self) -> None:
        """Retrieving an unregistered name raises ImplantNotFoundError with available plugin names."""

        registry = core.ImplantRegistry()
        registry.register(_FirstSamplePlugin)

        with pytest.raises(config.ImplantNotFoundError) as exc_info:
            registry.get("unknown_plugin")

        assert exc_info.value.implant_name == "unknown_plugin"
        assert exc_info.value.available_implants == ("alpha_plugin",)

    def test_plugin_registry__get_from_empty_registry__raises_plugin_not_found_error_with_empty_available_tuple(self) -> None:
        """Querying an empty registry raises ImplantNotFoundError with empty available_implants tuple."""

        registry = core.ImplantRegistry()

        with pytest.raises(config.ImplantNotFoundError) as exc_info:
            registry.get("missing")

        assert exc_info.value.implant_name == "missing"
        assert exc_info.value.available_implants == ()

    def test_plugin_registry__names_empty__returns_empty_tuple(self) -> None:
        """A freshly initialized registry returns an empty tuple of plugin names."""

        registry = core.ImplantRegistry()

        assert registry.names() == ()

    def test_plugin_registry__names_multiple__returns_alphabetically_sorted_tuple(self) -> None:
        """Names returns an immutable tuple sorted in ascending alphabetical order."""

        registry = core.ImplantRegistry()

        registry.register(_SecondSamplePlugin)
        registry.register(_FirstSamplePlugin)

        assert registry.names() == ("alpha_plugin", "beta_plugin")

    def test_plugin_registry__multiple_instances__remain_strictly_isolated(self) -> None:
        """Mutations to one registry instance do not affect other instances."""

        first = core.ImplantRegistry()
        second = core.ImplantRegistry()

        first.register(_FirstSamplePlugin)

        assert first.names() == ("alpha_plugin",)
        assert second.names() == ()

    def test_plugin_registry__register_positional_only__rejects_keyword_arguments(self) -> None:
        """The register method enforces positional-only parameter delivery."""

        registry = core.ImplantRegistry()

        with pytest.raises(TypeError, match="positional-only"):
            registry.register(implant=_FirstSamplePlugin)  # type: ignore[call-arg]

    def test_plugin_registry__get_positional_only__rejects_keyword_arguments(self) -> None:
        """The get method enforces positional-only parameter delivery."""

        registry = core.ImplantRegistry()
        registry.register(_FirstSamplePlugin)

        with pytest.raises(TypeError, match="positional-only"):
            registry.get(name="alpha_plugin")  # type: ignore[call-arg]
