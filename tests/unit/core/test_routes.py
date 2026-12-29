"""Unit tests for canonical route definitions and normalization in declusor.core.routes."""

import pytest

from declusor import config, contract, core


class TestOfficialRoutesAndValidation:
    """Tests verifying OFFICIAL_ROUTES, EXIT_ROUTE, create_help_route, and route normalization."""

    def test_official_routes__canonical_names__match_official_route_enum(self) -> None:
        """OFFICIAL_ROUTES registers every OfficialRoute enum member."""

        expected = {member.value for member in config.OfficialRoute}
        assert set(core.OFFICIAL_ROUTES) == expected
        assert isinstance(core.EXIT_ROUTE, contract.RouteRegistration)

    def test_create_help_route__valid_router__returns_route_registration(self) -> None:
        """create_help_route returns a RouteRegistration bound to the help controller."""

        registration = core.create_help_route(core.Router())
        assert isinstance(registration, contract.RouteRegistration)

    def test_normalize_and_validate_routes__strips_whitespace_and_rejects_protected(self) -> None:
        """normalize_and_validate_routes trims names and rejects protected core routes."""

        normalized = core.normalize_and_validate_routes({"  custom  ": core.OFFICIAL_ROUTES["eval"]})
        assert list(normalized) == ["custom"]

        with pytest.raises(config.ImplantValidationError, match="protected route"):
            core.normalize_and_validate_routes({" help ": core.OFFICIAL_ROUTES["eval"]})

    def test_normalize_and_validate_routes__duplicate_after_strip__raises_validation_error(self) -> None:
        """Duplicate route names after whitespace stripping fail fast."""

        with pytest.raises(config.ImplantValidationError, match="duplicate"):
            core.normalize_and_validate_routes({"cmd": core.OFFICIAL_ROUTES["eval"], " cmd ": core.OFFICIAL_ROUTES["eval"]})

    def test_all_core_and_official_routes__complements_start_with_usage_prefix(self) -> None:
        """Core and official route help complements consistently begin with 'Usage: '."""

        assert core.EXIT_ROUTE.help.complement.startswith("Usage: exit.")
        assert core.CLEAR_ROUTE.help.complement.startswith("Usage: clear.")

        for name, registration in core.OFFICIAL_ROUTES.items():
            assert registration.help.complement.startswith("Usage: "), f"Route {name!r} missing 'Usage: ' prefix."

        assert "Quote code with spaces" in core.OFFICIAL_ROUTES["eval"].help.complement
