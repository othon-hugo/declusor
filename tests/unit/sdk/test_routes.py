"""Unit tests for canonical official routes in declusor.sdk.routes."""

from declusor import config, contract, sdk


class TestSdkOfficialRoutes:
    """Verify OFFICIAL_ROUTES definitions and positional completion modes."""

    def test_official_routes__covers_all_official_route_enum_members(self) -> None:
        """OFFICIAL_ROUTES registers every OfficialRoute enum member."""

        expected = {member.value for member in config.OfficialRoute}
        assert set(sdk.OFFICIAL_ROUTES) == expected
        assert all(isinstance(reg, contract.RouteRegistration) for reg in sdk.OFFICIAL_ROUTES.values())

    def test_official_routes__positional_completion_modes__match_route_contracts(self) -> None:
        """Verify declarative positional completion_modes on file and module routes."""

        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.LOAD.value].completion_modes == (config.RouteCompletionMode.MODULE_PATH,)
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.UPLOAD.value].completion_modes == (config.RouteCompletionMode.HOST_PATH,)
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.DOWNLOAD.value].completion_modes == (
            config.RouteCompletionMode.NONE,
            config.RouteCompletionMode.HOST_PATH,
        )
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.EXECUTE.value].completion_modes == (config.RouteCompletionMode.HOST_PATH,)
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.COMMAND.value].completion_modes == ()
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.EVAL.value].completion_modes == ()
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.SHELL.value].completion_modes == ()
        assert sdk.OFFICIAL_ROUTES[config.OfficialRoute.INFO.value].completion_modes == ()

    def test_official_routes__complements_start_with_usage_prefix(self) -> None:
        """Official route help complements consistently begin with 'Usage: '."""

        for name, registration in sdk.OFFICIAL_ROUTES.items():
            assert registration.help.complement.startswith("Usage: "), f"Route {name!r} missing 'Usage: ' prefix."
