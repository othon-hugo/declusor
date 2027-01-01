"""Unit tests for GetInfoDTO and GetInfo in declusor.command.get_info."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from declusor import config, contract, testing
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
    """Tests verifying GetInfo local session, network, and connection metadata formatting."""

    def test_get_info_execute__populated_session__renders_all_sections_without_connection_io(
        self,
        dummy_view: testing.DummyView,
        dummy_file_store: testing.DummyImplantFileStore,
        dummy_input_source: testing.DummyInputSource,
    ) -> None:
        """GetInfo renders session, network, and connection metadata without network I/O."""

        started = datetime(2026, 12, 14, 18, 30, 0, tzinfo=UTC)
        now = started + timedelta(minutes=4, seconds=12)

        conn = testing.DummyConnection(
            initial_state=contract.ConnectionState.CONNECTED,
            peer_address="10.10.14.5:51234",
            local_address="10.10.14.1:4444",
            metadata={
                "Framing": "chunked_tlv",
                "Python Runtime": "CPython 3.12.3",
                "Bytecode Mode": "bytecode",
            },
        )
        conn.timeout = 5.0
        session = contract.SessionContext(
            connection=conn,
            view=dummy_view,
            implant_processor=dummy_file_store,
            input_source=dummy_input_source,
            metadata=contract.SessionMetadata(
                implant_name="py_socket",
                transport_name="tcp",
                target_runtime="python",
                launcher_kind=config.LauncherKind.STAGED,
                listener_endpoint="0.0.0.0:4444",
                started_at=started,
            ),
        )

        session.execute(GetInfo(GetInfoDTO(), now_provider=lambda: now))

        assert conn.written == []
        assert dummy_view.binary_data == []
        assert len(dummy_view.messages) == 1

        output = dummy_view.messages[0]
        assert "Session Information" in output
        assert "Network Information" in output
        assert "Connection & Assets" in output
        assert "py_socket" in output
        assert "tcp" in output
        assert "python" in output
        assert "staged" in output
        assert "CONNECTED" in output
        assert "2026-12-14 18:30:00 UTC" in output
        assert "00:04:12" in output
        assert "interactive" in output
        assert "0.0.0.0:4444" in output
        assert "10.10.14.1:4444" in output
        assert "10.10.14.5:51234" in output
        assert "5s" in output
        assert "DummyOperationRenderer" in output
        assert "chunked_tlv" in output
        assert "CPython 3.12.3" in output
        assert "bytecode" in output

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
        assert "Listener" in output and "unknown" in output
        assert "Timeout" in output and "none" in output
        assert "Input" in output and "none" in output

    def test_get_info_execute__with_populated_modules_directory__displays_available_modules_summary(
        self,
        tmp_path: Path,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
    ) -> None:
        """GetInfo summarizes available module counts and categories when modules exist on disk."""

        (tmp_path / "assets" / "modules" / "discovery").mkdir(parents=True)
        (tmp_path / "assets" / "modules" / "collection").mkdir(parents=True)
        (tmp_path / "assets" / "modules" / "discovery" / "system.py").write_text("pass", encoding="utf-8")
        (tmp_path / "assets" / "modules" / "discovery" / "network.py").write_text("pass", encoding="utf-8")
        (tmp_path / "assets" / "modules" / "collection" / "ssh.py").write_text("pass", encoding="utf-8")

        file_store = testing.DummyImplantFileStore(filesystem=contract.ImplantFilesystem.from_root(tmp_path))
        session = contract.SessionContext(
            connection=dummy_connection,
            view=dummy_view,
            implant_processor=file_store,
            input_source=None,
        )

        session.execute(GetInfo())

        output = dummy_view.messages[0]
        assert "Modules" in output
        assert "3 (collection, discovery)" in output

    def test_get_info_execute__transport_metadata_and_hostile_escapes__renders_and_sanitizes(
        self,
        dummy_view: testing.DummyView,
        dummy_file_store: testing.DummyImplantFileStore,
    ) -> None:
        """GetInfo renders transport_metadata and strips ANSI/OSC-52 sequences from untrusted metadata."""

        conn = testing.DummyConnection(
            peer_address="10.0.0.9:1234\x1b]52;c;ZXZpbA==\x07",
            local_address="127.0.0.1:4444\x1b[31m",
            metadata={"Key\x1b[31m": "Val\x1b]52;c;AAAA\x07"},
        )
        session = contract.SessionContext(
            connection=conn,
            view=dummy_view,
            implant_processor=dummy_file_store,
            metadata=contract.SessionMetadata(
                listener_endpoint="127.0.0.1:4444\x1b[2J",
                transport_metadata={"Cipher": "HMAC-SHA256\x1b]52;c;BBBB\x07"},
            ),
        )

        session.execute(GetInfo())

        output = dummy_view.messages[0]
        assert "Cipher" in output
        assert "HMAC-SHA256" in output
        assert "\x1b" not in output
        assert "\x07" not in output
