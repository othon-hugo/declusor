"""Unit tests for ClearArguments and call_clear in declusor.controller.clear."""

from typing import is_typeddict

import pytest

from declusor import config, contract, testing
from declusor.controller import clear as clear_module


class TestClearArguments:
    """Tests verifying ClearArguments TypedDict invariants and contract compliance."""

    def test_clear_arguments__is_typeddict(self) -> None:
        """ClearArguments is a valid TypedDict type."""

        assert is_typeddict(clear_module.ClearArguments)

    def test_clear_arguments__total_is_false(self) -> None:
        """ClearArguments declares total=False allowing empty argument mappings."""

        assert clear_module.ClearArguments.__total__ is False


class TestClearController:
    """Tests verifying call_clear view clearing, continuation signal, and argument validation."""

    def test_call_clear__empty_request__clears_view_and_returns_continue(
        self,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
    ) -> None:
        """call_clear invokes view.clear(), performs no remote I/O, and returns CONTINUE."""

        req = testing.create_dummy_controller_request("", clear_module.ClearArguments)

        result = clear_module.call_clear(test_session, req)

        assert isinstance(result, contract.ControllerResult)
        assert result.action == contract.ControllerAction.CONTINUE
        assert dummy_view.clear_count == 1
        assert dummy_connection.written == []

    def test_call_clear__extraneous_arguments__raises_parser_error(
        self,
        test_session: contract.SessionContext,
        dummy_view: testing.DummyView,
    ) -> None:
        """call_clear rejects unexpected arguments fail-fast with ParserError without clearing view."""

        req = testing.create_dummy_controller_request("extra", clear_module.ClearArguments)

        with pytest.raises(config.ParserError):
            clear_module.call_clear(test_session, req)

        assert dummy_view.clear_count == 0
