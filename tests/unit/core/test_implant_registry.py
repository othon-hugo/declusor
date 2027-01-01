"""Unit tests for ImplantRegistry in declusor.core.implant."""

import pytest

from declusor import config, core, testing

_FirstSamplePlugin = testing.make_dummy_implant("alpha_plugin")
_SecondSamplePlugin = testing.make_dummy_implant("beta_plugin")


class TestImplantRegistry:
    """Tests verifying registration and lookup invariants on ImplantRegistry."""

    def test_plugin_registry__register_and_get__stores_and_retrieves_registered_plugin(self) -> None:
        """Registering a plugin allows retrieving it by its unique name identifier."""

        registry = core.ImplantRegistry()

        registry.register(_FirstSamplePlugin)

        assert registry.get("alpha_plugin") is _FirstSamplePlugin

    def test_plugin_registry__register_duplicate_name__raises_extension_registration_error(self) -> None:
        """Registering a duplicate plugin name raises ExtensionRegistrationError."""

        registry = core.ImplantRegistry()
        registry.register(_FirstSamplePlugin)

        with pytest.raises(config.ExtensionRegistrationError, match="Implant already registered: alpha_plugin"):
            registry.register(_FirstSamplePlugin)

    def test_plugin_registry__register_invalid_class__raises_validation_error(self) -> None:
        """ImplantRegistry.register validates contracts just like ImplantManager.register (LSP)."""

        class _NotAnImplant:
            name = "bad_implant"

        registry = core.ImplantRegistry()

        with pytest.raises(config.ImplantValidationError):
            registry.register(_NotAnImplant)  # type: ignore[arg-type]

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
