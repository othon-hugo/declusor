"""Unit tests for protected core routes and route normalization in declusor.core.routes."""

import pytest

from declusor import config, contract, core, sdk


class TestCoreRoutesAndValidation:
    """Tests verifying EXIT_ROUTE, CLEAR_ROUTE, create_help_route, and route normalization."""

    def test_create_help_route__valid_router__returns_route_registration(self) -> None:
        """create_help_route returns a RouteRegistration bound to the help controller."""

        registration = core.create_help_route(core.Router())
        assert isinstance(registration, contract.RouteRegistration)
        assert isinstance(core.EXIT_ROUTE, contract.RouteRegistration)
        assert isinstance(core.CLEAR_ROUTE, contract.RouteRegistration)

    def test_normalize_and_validate_routes__strips_whitespace_and_rejects_protected(self) -> None:
        """normalize_and_validate_routes trims names and rejects protected core routes."""

        normalized = core.normalize_and_validate_routes({"  custom  ": sdk.OFFICIAL_ROUTES["eval"]})
        assert list(normalized) == ["custom"]

        with pytest.raises(config.ImplantValidationError, match="protected route"):
            core.normalize_and_validate_routes({" help ": sdk.OFFICIAL_ROUTES["eval"]})

    def test_normalize_and_validate_routes__duplicate_after_strip__raises_validation_error(self) -> None:
        """Duplicate route names after whitespace stripping fail fast."""

        with pytest.raises(config.ImplantValidationError, match="duplicate"):
            core.normalize_and_validate_routes({"cmd": sdk.OFFICIAL_ROUTES["eval"], " cmd ": sdk.OFFICIAL_ROUTES["eval"]})

    def test_core_routes__complements_start_with_usage_prefix(self) -> None:
        """Core route help complements consistently begin with 'Usage: '."""

        assert core.EXIT_ROUTE.help.complement.startswith("Usage: exit.")
        assert core.CLEAR_ROUTE.help.complement.startswith("Usage: clear.")
