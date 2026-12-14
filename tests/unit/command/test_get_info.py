"""Unit tests for GetInfoDTO and GetInfo in declusor.command.get_info."""

from declusor import contract, testing
from declusor.command.get_info import GetInfo, GetInfoDTO


class TestGetInfoDTO:
    """Tests verifying GetInfoDTO immutability and equality invariants."""

    def test_get_info_dto__default_instantiation__is_hashable_and_equal(self) -> None:
        """GetInfoDTO instances are immutable, equal, and hashable."""

        first = GetInfoDTO()
        second = GetInfoDTO()

        assert first == second
        assert hash(first) == hash(second)


class TestGetInfoExecution:
    """Tests verifying GetInfo local session metadata formatting and zero remote traffic."""

    def test_get_info_execute__populated_session__renders_metadata_via_view_without_connection_io(
        self,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        dummy_file_store: testing.DummyImplantFileStore,
        dummy_input_source: testing.DummyInputSource,
    ) -> None:
        """GetInfo displays implant, transport, state, timeout, renderer, and input without network I/O."""

        dummy_connection.state = contract.ConnectionState.CONNECTED
        dummy_connection.timeout = 5.0
        session = contract.SessionContext(
            connection=dummy_connection,
            view=dummy_view,
            implant_processor=dummy_file_store,
            input_source=dummy_input_source,
            implant_name="py_socket",
            transport_name="tcp",
        )

        session.execute(GetInfo(GetInfoDTO()))

        assert dummy_connection.written == []
        assert dummy_view.binary_data == []
        assert len(dummy_view.messages) == 1

        output = dummy_view.messages[0]
        assert "Session Information" in output
        assert "py_socket" in output
        assert "tcp" in output
        assert "CONNECTED" in output
        assert "5s" in output
        assert "DummyOperationRenderer" in output
        assert "interactive" in output

    def test_get_info_execute__minimal_session__renders_fallback_values(
        self,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """GetInfo displays fallback 'unknown' and 'none' labels when optional metadata is absent."""

        session = contract.SessionContext(
            connection=dummy_connection,
            view=dummy_view,
            implant_processor=dummy_file_store,
            input_source=None,
        )

        session.execute(GetInfo())

        assert dummy_connection.written == []
        assert len(dummy_view.messages) == 1

        output = dummy_view.messages[0]
        assert "Implant" in output and "unknown" in output
        assert "Transport" in output and "unknown" in output
        assert "Timeout" in output and "none" in output
        assert "Input" in output and "none" in output
