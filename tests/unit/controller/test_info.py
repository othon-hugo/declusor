"""Unit tests for InfoArguments and call_info in declusor.controller.info."""

from typing import is_typeddict

import pytest

from declusor import config, contract, testing
from declusor.controller import info as info_module


class TestInfoArguments:
    """Tests verifying InfoArguments TypedDict invariants and contract compliance."""

    def test_info_arguments__is_typeddict(self) -> None:
        """InfoArguments is a valid TypedDict type."""

        assert is_typeddict(info_module.InfoArguments)

    def test_info_arguments__total_is_false(self) -> None:
        """InfoArguments declares total=False allowing empty argument mappings."""

        assert info_module.InfoArguments.__total__ is False


class TestInfoController:
    """Tests verifying call_info session metadata display and argument validation."""

    def test_call_info__empty_request__displays_session_info_and_returns_continue(
        self,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        dummy_file_store: testing.DummyImplantFileStore,
        dummy_input_source: testing.DummyInputSource,
    ) -> None:
        """call_info executes GetInfo, formats metadata via IView, and returns CONTINUE."""

        dummy_connection.state = contract.ConnectionState.CONNECTED
        session = contract.SessionContext(
            connection=dummy_connection,
            view=dummy_view,
            implant_processor=dummy_file_store,
            input_source=dummy_input_source,
            metadata=contract.SessionMetadata(
                implant_name="shell_socket",
                transport_name="xor",
                listener_endpoint="127.0.0.1:4444",
            ),
        )
        req = testing.create_dummy_controller_request("", info_module.InfoArguments)

        result = info_module.call_info(session, req)

        assert isinstance(result, contract.ControllerResult)
        assert result.action == contract.ControllerAction.CONTINUE
        assert dummy_connection.written == []
        assert len(dummy_view.messages) == 1
        assert "shell_socket" in dummy_view.messages[0]
        assert "xor" in dummy_view.messages[0]
        assert "127.0.0.1:4444" in dummy_view.messages[0]

    def test_call_info__extraneous_arguments__raises_parser_error(
        self,
        test_session: contract.SessionContext,
    ) -> None:
        """call_info rejects unexpected arguments fail-fast with ParserError."""

        req = testing.create_dummy_controller_request("--unexpected", info_module.InfoArguments)

        with pytest.raises(config.ParserError):
            info_module.call_info(test_session, req)
