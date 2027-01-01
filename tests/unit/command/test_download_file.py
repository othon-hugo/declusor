"""Unit tests for DownloadFileDTO and DownloadFile in declusor.command.download_file."""

from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Final

import pytest

from declusor import config, contract, testing, util
from declusor.command.base import BaseRenderedCommand
from declusor.command.download_file import DownloadFile, DownloadFileDTO

TEST_BINARY_CONTENT: Final[bytes] = b"\x00\x01\x02\x7fELF\xfe\xff\nline2"
RENDERED_DOWNLOAD_PAYLOAD: Final[str] = "rendered_download_payload"
VALID_REMOTE_PATH: Final[str] = "/remote/target/archive.bin"
PADDED_REMOTE_PATH: Final[str] = "   /remote/target/archive.bin \t "


class TestDownloadFileDTO:
    """Tests verifying DownloadFileDTO validation, destination resolution, immutability, and equality."""

    def test_download_file_dto_init__source_path_only__derives_local_filename_in_base_dir(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO derives local destination filename from remote basename when omitted."""

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        assert dto.source_path == VALID_REMOTE_PATH
        assert dto.destination_path == (tmp_path / "archive.bin").resolve()

    def test_download_file_dto_init__padded_source_path__strips_whitespace(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO normalizes surrounding whitespace on source_path."""

        dto = DownloadFileDTO(source_path=PADDED_REMOTE_PATH, base_dir=tmp_path)

        assert dto.source_path == VALID_REMOTE_PATH
        assert dto.destination_path == (tmp_path / "archive.bin").resolve()

    def test_download_file_dto_init__explicit_destination_path_and_str__resolves_target_file(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO accepts both Path and str destinations and resolves them cleanly."""

        dest = tmp_path / "custom_output.bin"
        dto_from_path = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)
        dto_from_str = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=str(dest))

        assert dto_from_path.destination_path == dest.resolve()
        assert dto_from_str.destination_path == dest.resolve()

    def test_download_file_dto_init__relative_destination_with_base_dir__resolves_absolute_path(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO resolves relative destination paths against base_dir."""

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path="local_copy.bin", base_dir=tmp_path)

        assert dto.destination_path == (tmp_path / "local_copy.bin").resolve()
        assert dto.destination_path.is_absolute()

    def test_download_file_dto_init__existing_directory_destination__appends_remote_basename(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO appends remote basename when destination points to an existing directory."""

        out_dir = tmp_path / "downloads"
        out_dir.mkdir()

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=out_dir)

        assert dto.destination_path == (out_dir / "archive.bin").resolve()

    def test_download_file_dto_init__windows_remote_path__extracts_basename(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO extracts basename from Windows backslash-delimited remote paths."""

        dto = DownloadFileDTO(source_path=r"C:\Users\Admin\secret.dat", base_dir=tmp_path)

        assert dto.destination_path == (tmp_path / "secret.dat").resolve()

    @pytest.mark.parametrize("invalid_source", ["", " ", "\t", "\n", "   \t\r\n  "])
    def test_download_file_dto_init__empty_source_path__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_source: str,
    ) -> None:
        """DownloadFileDTO rejects empty or whitespace-only source paths."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(source_path=invalid_source, base_dir=tmp_path)

        assert exc_info.value.field == "source_path"
        assert "Source path cannot be empty." in str(exc_info.value)

    @pytest.mark.parametrize("invalid_source", ["/etc/pass\x00wd", "/tmp/bad\nname", "/tmp/\x1bfile"])
    def test_download_file_dto_init__control_or_null_bytes_in_source__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_source: str,
    ) -> None:
        """DownloadFileDTO rejects null bytes and ASCII control characters in source_path."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(source_path=invalid_source, base_dir=tmp_path)

        assert exc_info.value.field == "source_path"

    @pytest.mark.parametrize("invalid_basename_source", ["/", ".", ".."])
    def test_download_file_dto_init__underivable_basename_without_file_dest__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_basename_source: str,
    ) -> None:
        """DownloadFileDTO rejects remote paths whose basename cannot form a local filename."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(source_path=invalid_basename_source, base_dir=tmp_path)

        assert exc_info.value.field == "source_path"

    def test_download_file_dto_init__nonexistent_destination_parent__raises_storage_validation_error(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO raises StorageValidationError when destination parent directory is missing."""

        missing_dest = tmp_path / "missing_dir" / "out.bin"

        with pytest.raises(config.StorageValidationError, match="parent directory"):
            DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=missing_dest)

    @pytest.mark.parametrize("invalid_dest", ["", "   ", "/tmp/out\x00.bin", "/tmp/out\n.bin"])
    def test_download_file_dto_init__invalid_destination__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_dest: str,
    ) -> None:
        """DownloadFileDTO rejects empty, null-byte, or control-character destinations."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=invalid_dest, base_dir=tmp_path)

        assert exc_info.value.field == "destination"

    def test_download_file_dto_immutability__reassign_field__raises_frozen_instance_error(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO is frozen and prevents attribute mutation."""

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        with pytest.raises(FrozenInstanceError):
            dto.source_path = "/other/path"  # type: ignore[misc]

    def test_download_file_dto_equality__identical_and_different_fields__compares_deterministically(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFileDTO instances with matching normalized fields evaluate equal and hash identically."""

        first = DownloadFileDTO(source_path=VALID_REMOTE_PATH, base_dir=tmp_path)
        second = DownloadFileDTO(source_path=PADDED_REMOTE_PATH, destination_path=tmp_path / "archive.bin")
        different = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=tmp_path / "other.bin")

        assert first == second
        assert hash(first) == hash(second)
        assert first != different


class TestDownloadFileExecution:
    """Tests verifying DownloadFile inheritance, opcode binding, Base64 decoding, binary isolation, and errors."""

    def test_download_file_inheritance__subclasses_base_rendered_command_and_sets_read_file_opcode(
        self,
        tmp_path: Path,
    ) -> None:
        """DownloadFile inherits from BaseRenderedCommand and binds OperationCode.READ_FILE."""

        assert issubclass(DownloadFile, BaseRenderedCommand)

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, base_dir=tmp_path)
        cmd = DownloadFile(dto)

        assert cmd._opcode == config.OperationCode.READ_FILE
        assert cmd._argument == VALID_REMOTE_PATH

    def test_download_file_init__non_positive_max_bytes__raises_value_error(self, tmp_path: Path) -> None:
        """DownloadFile rejects non-positive max_bytes values fail-fast."""

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        with pytest.raises(ValueError, match="max_bytes must be positive"):
            DownloadFile(dto, max_bytes=0)

        with pytest.raises(TypeError, match="integer"):
            DownloadFile(dto, max_bytes=True)

    def test_download_file_read_response__remote_err_with_ansi_escapes__sanitizes_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """DownloadFile strips terminal control characters from remote ERR: payloads."""

        dest = tmp_path / "should_not_exist.bin"
        dummy_connection.incoming_chunks = [b"ERR:denied\x1b]52;c;ZXZpbA==\x07\x9b31m!\n"]

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)

        with pytest.raises(config.CommandError, match="denied") as exc_info:
            DownloadFile(dto).read_response(test_session)

        assert "\x1b" not in str(exc_info.value)
        assert "\x07" not in str(exc_info.value)
        assert "\x9b" not in str(exc_info.value)
        assert not dest.exists()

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

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)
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

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)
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

        dto = DownloadFileDTO(source_path="/missing", destination_path=dest)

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

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)

        with pytest.raises(config.CommandError, match="Malformed or empty"):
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

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)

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

        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)

        with pytest.raises(config.CommandError, match="exceeds maximum download size"):
            DownloadFile(dto, max_bytes=64).read_response(test_session)

        assert not dest.exists()
        assert dummy_connection.is_closed is True

    @pytest.mark.parametrize("rendered_value", [None, ""])
    def test_download_file_send_request__unsupported_or_empty_renderer__raises_invalid_operation(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_renderer: testing.DummyOperationRenderer,
        rendered_value: str | None,
    ) -> None:
        """DownloadFile raises InvalidOperation when renderer returns None or an empty string."""

        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, rendered_value)
        dto = DownloadFileDTO(source_path=VALID_REMOTE_PATH, base_dir=tmp_path)

        with pytest.raises(config.InvalidOperation, match="READ_FILE"):
            DownloadFile(dto).send_request(test_session)

    def test_download_file_lifecycle__kilobyte_payload__reports_human_readable_size(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
        dummy_view: testing.DummyView,
    ) -> None:
        """DownloadFile appends a binary unit summary when downloaded size is at least 1 KiB."""

        dest = tmp_path / "two_kib.bin"
        payload = b"A" * 2048
        encoded = util.convert_to_base64(payload)
        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, RENDERED_DOWNLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [f"OK:{encoded}\n".encode("ascii")]

        test_session.execute(DownloadFile(DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)))

        assert len(dummy_view.success_messages) == 1
        assert "(2048 bytes, 2.0 KiB)" in dummy_view.success_messages[0]

    def test_download_file_read_response__single_byte_chunks_with_noise__streams_atomically(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """Incremental Base64 streaming decodes unaligned chunks cleanly into an atomic 0600 file."""

        dest = tmp_path / "streamed.bin"
        payload = TEST_BINARY_CONTENT * 25
        raw_stream = b"warning noise\nOK:" + util.convert_to_base64(payload).encode("ascii") + b"\r\n"
        dummy_connection.incoming_chunks = [raw_stream[i : i + 3] for i in range(0, len(raw_stream), 3)]

        DownloadFile(DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)).read_response(test_session)

        assert dest.read_bytes() == payload
        assert (dest.stat().st_mode & 0o777) == 0o600
        assert [p.name for p in tmp_path.iterdir()] == ["streamed.bin"]

    def test_download_file_read_response__corrupt_chunk_mid_stream__leaves_no_temp_file(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """Corrupt Base64 mid-stream removes the temporary sibling file without creating destination."""

        dest = tmp_path / "broken.bin"
        valid_prefix = util.convert_to_base64(b"hello world!").encode("ascii")
        dummy_connection.incoming_chunks = [b"OK:" + valid_prefix, b"!!!!\n"]

        with pytest.raises(config.CommandError, match="Failed to decode remote file payload"):
            DownloadFile(DownloadFileDTO(source_path=VALID_REMOTE_PATH, destination_path=dest)).read_response(test_session)

        assert not dest.exists()
        assert list(tmp_path.iterdir()) == []
