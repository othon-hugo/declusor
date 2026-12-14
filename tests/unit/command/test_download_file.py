"""Unit tests for DownloadFileDTO and DownloadFile in declusor.command.download_file."""

from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Final

import pytest

from declusor import config, contract, testing, util
from declusor.command.download_file import DownloadFile, DownloadFileDTO

# [Constants & Invariants]

TEST_BINARY_CONTENT: Final[bytes] = b"\x00\x01\x02\x7fELF\xfe\xff\nline2"
RENDERED_DOWNLOAD_PAYLOAD: Final[str] = "rendered_download_payload"
VALID_REMOTE_PATH: Final[str] = "/remote/target/archive.bin"
PADDED_REMOTE_PATH: Final[str] = "   /remote/target/archive.bin \t "


class TestDownloadFileDTO:
    """Tests verifying DownloadFileDTO validation, destination resolution, and immutability."""

    def test_download_file_dto_init__remote_path_only__derives_local_filename_in_base_dir(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO derives local destination filename from remote basename when omitted."""

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        assert dto.remote_path == VALID_REMOTE_PATH
        assert dto.destination_path == (tmp_path / "archive.bin").resolve()

    def test_download_file_dto_init__padded_remote_path__strips_whitespace(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO normalizes surrounding whitespace on remote_path."""

        dto = DownloadFileDTO(remote_path=PADDED_REMOTE_PATH, base_dir=tmp_path)

        assert dto.remote_path == VALID_REMOTE_PATH
        assert dto.destination_path == (tmp_path / "archive.bin").resolve()

    def test_download_file_dto_init__explicit_destination_file__resolves_target_file(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO resolves an explicit destination file path cleanly."""

        dest = tmp_path / "custom_output.bin"
        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=dest)

        assert dto.destination_path == dest.resolve()

    def test_download_file_dto_init__existing_directory_destination__appends_remote_basename(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO appends remote basename when destination points to an existing directory."""

        out_dir = tmp_path / "downloads"
        out_dir.mkdir()

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=out_dir)

        assert dto.destination_path == (out_dir / "archive.bin").resolve()

    def test_download_file_dto_init__windows_remote_path__extracts_basename(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO extracts basename from Windows backslash-delimited remote paths."""

        dto = DownloadFileDTO(remote_path=r"C:\Users\Admin\secret.dat", base_dir=tmp_path)

        assert dto.destination_path == (tmp_path / "secret.dat").resolve()

    @pytest.mark.parametrize("invalid_remote", ["", " ", "\t", "\n", "   \t\r\n  "])
    def test_download_file_dto_init__empty_remote_path__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_remote: str,
    ) -> None:
        """DownloadFileDTO rejects empty or whitespace-only remote paths."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(remote_path=invalid_remote, base_dir=tmp_path)

        assert exc_info.value.field == "remote_path"
        assert "Remote path cannot be empty." in str(exc_info.value)

    @pytest.mark.parametrize("invalid_remote", ["/etc/pass\x00wd", "/tmp/bad\nname", "/tmp/\x1bfile"])
    def test_download_file_dto_init__control_or_null_bytes_in_remote__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_remote: str,
    ) -> None:
        """DownloadFileDTO rejects null bytes and ASCII control characters in remote_path."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(remote_path=invalid_remote, base_dir=tmp_path)

        assert exc_info.value.field == "remote_path"

    def test_download_file_dto_init__nonexistent_destination_parent__raises_storage_validation_error(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO raises StorageValidationError when destination parent directory is missing."""

        missing_dest = tmp_path / "missing_dir" / "out.bin"

        with pytest.raises(config.StorageValidationError, match="parent directory"):
            DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=missing_dest)

    @pytest.mark.parametrize("invalid_dest", ["", "   ", "/tmp/out\x00.bin", "/tmp/out\n.bin"])
    def test_download_file_dto_init__invalid_destination__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_dest: str,
    ) -> None:
        """DownloadFileDTO rejects empty, null-byte, or control-character destinations."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=invalid_dest, base_dir=tmp_path)

        assert exc_info.value.field == "destination"

    def test_download_file_dto_immutability__reassign_field__raises_frozen_instance_error(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO is frozen and prevents attribute mutation."""

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        with pytest.raises(FrozenInstanceError):
            dto.remote_path = "/other/path"  # type: ignore[misc]


class TestDownloadFileExecution:
    """Tests verifying DownloadFile request rendering, Base64 decoding, binary isolation, and errors."""

    def test_download_file_init__non_positive_max_bytes__raises_value_error(self, tmp_path: Path) -> None:
        """DownloadFile rejects non-positive max_bytes values fail-fast."""

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        with pytest.raises(ValueError, match="max_bytes must be positive"):
            DownloadFile(dto, max_bytes=0)

    def test_download_file_lifecycle__valid_binary_payload__writes_exact_bytes_without_view_binary_leak(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
        dummy_view: testing.DummyView,
    ) -> None:
        """DownloadFile saves exact binary content locally and never leaks raw bytes to view.binary_data."""

        dest = tmp_path / "saved.bin"
        encoded = util.convert_to_base64(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, RENDERED_DOWNLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [f"OK:{encoded[:8]}".encode("ascii"), f"{encoded[8:]}\n".encode("ascii")]

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=dest)
        test_session.execute(DownloadFile(dto))

        assert dummy_renderer.render_calls == [(config.OperationCode.READ_FILE, (VALID_REMOTE_PATH,))]
        assert dummy_connection.written == [RENDERED_DOWNLOAD_PAYLOAD.encode("utf-8")]
        assert dest.read_bytes() == TEST_BINARY_CONTENT
        assert dummy_view.binary_data == []
        assert len(dummy_view.success_messages) == 1
        assert str(len(TEST_BINARY_CONTENT)) in dummy_view.success_messages[0]

    def test_download_file_lifecycle__empty_remote_file__creates_zero_byte_local_file(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """DownloadFile handles empty 0-byte remote files signaled by 'OK:'."""

        dest = tmp_path / "empty.bin"
        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, RENDERED_DOWNLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [b"OK:\n"]

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=dest)
        test_session.execute(DownloadFile(dto))

        assert dest.exists()
        assert dest.read_bytes() == b""

    def test_download_file_read_response__remote_err_envelope__raises_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """DownloadFile propagates remote ERR:<reason> envelopes as CommandError without creating destination."""

        dest = tmp_path / "should_not_exist.bin"
        dummy_connection.incoming_chunks = [b"ERR:file does not exist: /missing\n"]

        dto = DownloadFileDTO(remote_path="/missing", destination_path=dest)

        with pytest.raises(config.CommandError, match="file does not exist"):
            DownloadFile(dto).read_response(test_session)

        assert not dest.exists()

    def test_download_file_read_response__malformed_or_empty_stream__raises_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """DownloadFile raises CommandError when remote response lacks a valid protocol envelope."""

        dest = tmp_path / "bad.bin"
        dummy_connection.incoming_chunks = [b"unexpected noise\n"]

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=dest)

        with pytest.raises(config.CommandError, match="Malformed or empty response"):
            DownloadFile(dto).read_response(test_session)

        assert not dest.exists()

    def test_download_file_read_response__invalid_base64__raises_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """DownloadFile raises CommandError when the OK: payload contains invalid Base64."""

        dest = tmp_path / "corrupt.bin"
        dummy_connection.incoming_chunks = [b"OK:!!!not-valid-base64!!!\n"]

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=dest)

        with pytest.raises(config.CommandError, match="Failed to decode remote file payload"):
            DownloadFile(dto).read_response(test_session)

        assert not dest.exists()

    def test_download_file_read_response__exceeds_wire_limit__raises_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """DownloadFile aborts with CommandError when incoming stream exceeds bounded size ceiling."""

        dest = tmp_path / "oversize.bin"
        oversized_payload = util.convert_to_base64(b"X" * 2048)
        dummy_connection.incoming_chunks = [f"OK:{oversized_payload}\n".encode("ascii")]

        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, destination_path=dest)

        with pytest.raises(config.CommandError, match="exceeds maximum download size"):
            DownloadFile(dto, max_bytes=64).read_response(test_session)

        assert not dest.exists()

    def test_download_file_send_request__unsupported_renderer__raises_invalid_operation(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """DownloadFile raises InvalidOperation when renderer does not support READ_FILE."""

        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, None)
        dto = DownloadFileDTO(remote_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        with pytest.raises(config.InvalidOperation, match="file download operation"):
            DownloadFile(dto).send_request(test_session)
