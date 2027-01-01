"""Unit tests for TransportRegistry registration, lookup, and error handling."""

import pytest

from declusor import config, core, testing


class TestTransportRegistry:
    """Verify TransportRegistry register, get, and names operations."""

    def test_register_and_get__valid_transport__returns_registered_extension(self) -> None:
        """Registered transport extensions can be retrieved by name."""

        registry = core.TransportRegistry()
        registry.register(testing.DummyTransportExtension)

        assert registry.get(testing.DummyTransportExtension.name) is testing.DummyTransportExtension
        assert registry.names() == (testing.DummyTransportExtension.name,)

    def test_register__duplicate_name__raises_extension_registration_error(self) -> None:
        """Registering a duplicate transport name raises ExtensionRegistrationError."""

        registry = core.TransportRegistry()
        registry.register(testing.DummyTransportExtension)

        with pytest.raises(config.ExtensionRegistrationError, match="already registered"):
            registry.register(testing.DummyTransportExtension)

    def test_register__invalid_class__raises_validation_error(self) -> None:
        """TransportRegistry.register validates contracts just like TransportManager.register (LSP)."""

        class _NotATransport:
            name = "bad_transport"

        registry = core.TransportRegistry()

        with pytest.raises(config.TransportValidationError):
            registry.register(_NotATransport)  # type: ignore[arg-type]

    def test_get__unknown_name__raises_transport_not_found_error(self) -> None:
        """Retrieving an unregistered transport raises TransportNotFoundError with available names."""

        registry = core.TransportRegistry()
        registry.register(testing.DummyTransportExtension)

        with pytest.raises(config.TransportNotFoundError) as exc_info:
            registry.get("missing")

        assert exc_info.value.transport_name == "missing"
        assert exc_info.value.available_transports == (testing.DummyTransportExtension.name,)
