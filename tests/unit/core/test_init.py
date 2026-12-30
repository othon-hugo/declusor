"""Unit tests for public package exports in declusor.core.__init__."""

from declusor import core


class TestCoreExports:
    """Tests verifying public symbols exported by declusor.core."""

    def test_core_all__contains_all_public_symbols(self) -> None:
        """The core package exports its components, implant/transport managers, exceptions, and official routes."""

        expected = [
            "Application",
            "CLEAR_ROUTE",
            "DeclusorNamespace",
            "DeclusorParser",
            "EXIT_ROUTE",
            "ImplantManager",
            "ImplantRegistry",
            "LauncherRenderer",
            "Router",
            "TransportManager",
            "TransportRegistry",
            "create_help_route",
            "ensure_session_compatibility",
            "evaluate_session_compatibility",
            "find_compatible_implants",
            "find_compatible_transports",
            "normalize_and_validate_routes",
        ]

        assert core.__all__ == expected

    def test_core_exports__every_symbol_in_all__is_accessible_on_module(self) -> None:
        """Every symbol listed in __all__ is an accessible attribute of the core module."""

        for name in core.__all__:
            assert name in dir(core), f"declusor.core is missing expected export: {name}"

    def test_core_exports__component_classes__match_submodule_classes(self) -> None:
        """Component classes exported from core match their respective submodule definitions."""

        from declusor.core.application import Application
        from declusor.core.implant import ImplantManager, ImplantRegistry
        from declusor.core.launcher import LauncherRenderer
        from declusor.core.parser import DeclusorNamespace, DeclusorParser
        from declusor.core.router import Router
        from declusor.core.routes import CLEAR_ROUTE, EXIT_ROUTE, create_help_route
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
        assert core.create_help_route is create_help_route

    def test_core_routes__does_not_reexport_official_routes(self) -> None:
        """Verify OFFICIAL_ROUTES moved exclusively to declusor.sdk."""

        assert "OFFICIAL_ROUTES" not in core.__all__
        assert not hasattr(core, "OFFICIAL_ROUTES")
