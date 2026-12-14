"""Unit tests for public package exports in declusor.core.__init__."""

from declusor import config, contract, core


class TestCoreExports:
    """Tests verifying public symbols exported by declusor.core."""

    def test_core_all__contains_all_public_symbols(self) -> None:
        """The core package exports its components, implant/transport managers, exceptions, and official routes."""

        expected = [
            "Application",
            "AssetProcessor",
            "BaseOperationRenderer",
            "CLEAR_ROUTE",
            "ConnectorTemplateStore",
            "DeclusorNamespace",
            "DeclusorParser",
            "DuplicateRouteError",
            "EXIT_ROUTE",
            "ImplantError",
            "ImplantManager",
            "ImplantNotFoundError",
            "ImplantRegistry",
            "ImplantValidationError",
            "IncompatibleSessionError",
            "LauncherDeliveryError",
            "LauncherRenderer",
            "OFFICIAL_ROUTES",
            "ParserError",
            "Router",
            "RouterError",
            "TransportError",
            "TransportManager",
            "TransportNotFoundError",
            "TransportRegistry",
            "TransportValidationError",
            "create_help_route",
            "decode_staged_payload",
            "ensure_session_compatibility",
            "evaluate_session_compatibility",
            "find_compatible_implants",
            "find_compatible_transports",
            "normalize_and_validate_routes",
            "validate_implant_launchers",
        ]

        assert core.__all__ == expected

    def test_core_exports__every_symbol_in_all__is_accessible_on_module(self) -> None:
        """Every symbol listed in __all__ is an accessible attribute of the core module."""

        for name in core.__all__:
            assert name in dir(core), f"declusor.core is missing expected export: {name}"

    def test_core_exports__exception_reexports__match_config_exceptions(self) -> None:
        """Exception symbols re-exported from core are identical to their config definitions."""

        assert core.DuplicateRouteError is config.DuplicateRouteError
        assert core.LauncherDeliveryError is config.LauncherDeliveryError
        assert core.ParserError is config.ParserError
        assert core.ImplantError is config.ImplantError
        assert core.ImplantNotFoundError is config.ImplantNotFoundError
        assert core.ImplantValidationError is config.ImplantValidationError
        assert core.TransportError is config.TransportError
        assert core.TransportNotFoundError is config.TransportNotFoundError
        assert core.TransportValidationError is config.TransportValidationError
        assert core.RouterError is config.RouterError

    def test_core_exports__component_classes__match_submodule_classes(self) -> None:
        """Component classes exported from core match their respective submodule definitions."""

        from declusor.core.application import Application
        from declusor.core.implant import ImplantManager, ImplantRegistry
        from declusor.core.launcher import LauncherRenderer
        from declusor.core.parser import DeclusorNamespace, DeclusorParser
        from declusor.core.router import Router
        from declusor.core.routes import CLEAR_ROUTE, EXIT_ROUTE, OFFICIAL_ROUTES, create_help_route
        from declusor.core.transport import TransportManager, TransportRegistry

        assert core.Application is Application
        assert core.LauncherRenderer is LauncherRenderer
        assert core.DeclusorNamespace is DeclusorNamespace
        assert core.DeclusorParser is DeclusorParser
        assert core.ImplantManager is ImplantManager
        assert core.ImplantRegistry is ImplantRegistry
        assert core.TransportManager is TransportManager
        assert core.TransportRegistry is TransportRegistry
        assert core.Router is Router
        assert core.CLEAR_ROUTE is CLEAR_ROUTE
        assert core.EXIT_ROUTE is EXIT_ROUTE
        assert core.OFFICIAL_ROUTES is OFFICIAL_ROUTES
        assert core.create_help_route is create_help_route

    def test_core_official_routes__names_and_registrations__are_available_for_implants(self) -> None:
        """Official implant routes form an immutable reusable route table."""

        assert set(core.OFFICIAL_ROUTES) == {"load", "command", "eval", "shell", "upload", "download", "execute", "info"}
        assert all(isinstance(registration, contract.RouteRegistration) for registration in core.OFFICIAL_ROUTES.values())
