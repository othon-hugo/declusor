"""Unit tests for UploadFileDTO and UploadFile in declusor.command.upload_file."""

from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Final

import pytest

from declusor import config, contract, testing, util
from declusor.command.base import BaseFileCommand
from declusor.command.upload_file import UploadFile, UploadFileDTO

TEST_SCRIPT_CONTENT: Final[bytes] = b"#!/bin/sh\necho 'running test script'\n"
TEST_BINARY_CONTENT: Final[bytes] = b"\x00\x01\x02\x03\x04\xfe\xff"
RENDERED_UPLOAD_PAYLOAD: Final[str] = "rendered_upload_payload"
VALID_DESTINATION_PATH: Final[str] = "/remote/target/destination.bin"
PADDED_DESTINATION_PATH: Final[str] = "   /remote/target/destination.bin \t "


class TestUploadFileDTO:
    """Tests verifying UploadFileDTO validation, path resolution, immutability, and equality invariants."""

    def test_upload_file_dto_init__valid_filepath_without_destination__sets_destination_none(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFileDTO accepts a valid file path and sets destination to None by default."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file)

        assert isinstance(dto.source_path, Path)
        assert dto.source_path == payload_file.resolve()
        assert dto.destination_path is None

    def test_upload_file_dto_init__valid_filepath_with_clean_destination__preserves_destination(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFileDTO accepts a valid file path and preserves a clean remote destination string."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)

        assert dto.source_path == payload_file.resolve()
        assert dto.destination_path == VALID_DESTINATION_PATH

    def test_upload_file_dto_init__valid_filepath_with_padded_destination__normalizes_stripped_destination(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFileDTO strips leading and trailing whitespace from the destination path."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file, destination_path=PADDED_DESTINATION_PATH)

        assert dto.destination_path == VALID_DESTINATION_PATH

    def test_upload_file_dto_init__str_filepath__normalizes_to_resolved_path(self, tmp_path: Path) -> None:
        """UploadFileDTO accepts string file path and normalizes to a resolved Path."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=str(payload_file))

        assert isinstance(dto.source_path, Path)
        assert dto.source_path == payload_file.resolve()

    def test_upload_file_dto_init__relative_filepath__normalizes_to_resolved_path(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFileDTO normalizes relative file paths to absolute resolved Paths."""

        payload_file = tmp_path / "local_payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=Path("local_payload.bin"), base_dir=tmp_path)

        assert dto.source_path == payload_file.resolve()
        assert dto.source_path.is_absolute()

    def test_upload_file_dto_init__missing_file__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """UploadFileDTO rejects a non-existent file path with StorageValidationError."""

        missing_file = tmp_path / "missing_payload.bin"

        with pytest.raises(config.StorageValidationError) as exc_info:
            UploadFileDTO(source_path=missing_file)

        assert isinstance(exc_info.value, config.StorageError)
        assert "does not exist" in str(exc_info.value)

    def test_upload_file_dto_init__directory_path__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """UploadFileDTO rejects a directory path with StorageValidationError."""

        directory_path = tmp_path / "payloads_dir"
        directory_path.mkdir()

        with pytest.raises(config.StorageValidationError) as exc_info:
            UploadFileDTO(source_path=directory_path)

        assert isinstance(exc_info.value, config.StorageError)
        assert "is not a file" in str(exc_info.value)

    @pytest.mark.parametrize(
        "invalid_path",
        [
            "",
            " ",
            "\t",
            "\n",
            "\t\n",
            "\r\n",
            "   \t\n   ",
        ],
    )
    def test_upload_file_dto_init__empty_or_whitespace_filepath__raises_command_validation_error(
        self,
        invalid_path: str,
    ) -> None:
        """UploadFileDTO rejects empty or whitespace-only file paths with CommandValidationError."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            UploadFileDTO(source_path=invalid_path)

        assert exc_info.value.field == "source_path"
        assert exc_info.value.value == invalid_path
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "File path cannot be empty." in str(exc_info.value)

    @pytest.mark.parametrize(
        "invalid_path",
        [
            "/tmp/payload\x00.bin",
            "null\x00_data.bin",
        ],
    )
    def test_upload_file_dto_init__filepath_containing_null_bytes__raises_command_validation_error(
        self,
        invalid_path: str,
    ) -> None:
        """UploadFileDTO rejects file paths containing null bytes with CommandValidationError."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            UploadFileDTO(source_path=invalid_path)

        assert exc_info.value.field == "source_path"
        assert exc_info.value.value == invalid_path
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "File path cannot contain null bytes." in str(exc_info.value)

    @pytest.mark.parametrize(
        "invalid_dest",
        [
            "",
            " ",
            "\t",
            "\n",
            "\r\n",
            "   \t   \r\n   ",
        ],
    )
    def test_upload_file_dto_init__empty_or_whitespace_destination__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_dest: str,
    ) -> None:
        """UploadFileDTO rejects empty or whitespace-only destinations with CommandValidationError."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        with pytest.raises(config.CommandValidationError) as exc_info:
            UploadFileDTO(source_path=payload_file, destination_path=invalid_dest)

        assert exc_info.value.field == "destination"
        assert exc_info.value.value == invalid_dest
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "Destination path cannot be empty." in str(exc_info.value)

    @pytest.mark.parametrize(
        "invalid_dest",
        [
            "/tmp/out\x00.bin",
            "dest\x00",
            "/path/with/\x00/null",
        ],
    )
    def test_upload_file_dto_init__destination_containing_null_bytes__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_dest: str,
    ) -> None:
        """UploadFileDTO rejects destination paths containing null bytes with CommandValidationError."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        with pytest.raises(config.CommandValidationError) as exc_info:
            UploadFileDTO(source_path=payload_file, destination_path=invalid_dest)

        assert exc_info.value.field == "destination"
        assert exc_info.value.value == invalid_dest
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "Destination path cannot contain null bytes." in str(exc_info.value)

    @pytest.mark.parametrize(
        "invalid_dest",
        [
            "/tmp/out\n.bin",
            "/tmp/out\r.bin",
            "/tmp/out\x1b.bin",
            "/tmp/out\x07.bin",
            "/tmp/out\x1f.bin",
        ],
    )
    def test_upload_file_dto_init__destination_containing_control_characters__raises_command_validation_error(
        self,
        tmp_path: Path,
        invalid_dest: str,
    ) -> None:
        """UploadFileDTO rejects destination paths containing control characters or newlines."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        with pytest.raises(config.CommandValidationError) as exc_info:
            UploadFileDTO(source_path=payload_file, destination_path=invalid_dest)

        assert exc_info.value.field == "destination"
        assert exc_info.value.value == invalid_dest
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "Destination path cannot contain control characters or newlines." in str(exc_info.value)

    def test_upload_file_dto_immutability__reassign_attribute__raises_frozen_instance_error(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFileDTO is frozen and raises FrozenInstanceError on attribute reassignment."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)

        with pytest.raises(FrozenInstanceError):
            dto.source_path = tmp_path / "other.bin"  # type: ignore[misc]

        with pytest.raises(FrozenInstanceError):
            dto.destination_path = "/other/path.bin"  # type: ignore[misc]

    def test_upload_file_dto_equality__identical_fields__evaluates_equal(self, tmp_path: Path) -> None:
        """UploadFileDTO instances with identical fields evaluate equal."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto_first = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)
        dto_second = UploadFileDTO(source_path=str(payload_file), destination_path=PADDED_DESTINATION_PATH)

        assert dto_first == dto_second
        assert hash(dto_first) == hash(dto_second)

    def test_upload_file_dto_equality__different_destinations__evaluates_unequal(self, tmp_path: Path) -> None:
        """UploadFileDTO instances with different destinations evaluate unequal."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto_first = UploadFileDTO(source_path=payload_file, destination_path=None)
        dto_second = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)

        assert dto_first != dto_second


class TestUploadFile:
    """Tests verifying UploadFile request transmission, opcode binding, argument generation, and streaming."""

    def test_upload_file_inheritance__subclasses_base_file_command(self) -> None:
        """UploadFile inherits from BaseFileCommand parameterized with UploadFileDTO."""

        assert issubclass(UploadFile, BaseFileCommand)

    def test_upload_file_init__sets_store_file_opcode(self, tmp_path: Path) -> None:
        """UploadFile initializes with the STORE_FILE operation code."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file)
        command = UploadFile(dto)

        assert command._opcode == config.OperationCode.STORE_FILE

    def test_upload_file_operation_arguments__without_destination__returns_empty_tuple(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFile._operation_arguments returns an empty tuple when destination is None."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file, destination_path=None)
        command = UploadFile(dto)

        assert command._operation_arguments() == ()

    def test_upload_file_operation_arguments__with_destination__returns_destination_tuple(
        self,
        tmp_path: Path,
    ) -> None:
        """UploadFile._operation_arguments returns a single-element tuple containing the destination."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)

        dto = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)
        command = UploadFile(dto)

        assert command._operation_arguments() == (VALID_DESTINATION_PATH,)

    def test_upload_file_send_request__without_destination__invokes_renderer_with_encoded_content_only(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """UploadFile invokes renderer with STORE_FILE opcode and encoded file content when destination is None."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, RENDERED_UPLOAD_PAYLOAD)

        dto = UploadFileDTO(source_path=payload_file, destination_path=None)
        command = UploadFile(dto)

        command.send_request(test_session)

        expected_b64 = util.convert_to_base64(TEST_BINARY_CONTENT)
        assert dummy_renderer.render_calls == [(config.OperationCode.STORE_FILE, (expected_b64,))]
        assert dummy_connection.written == [RENDERED_UPLOAD_PAYLOAD.encode("utf-8")]

    def test_upload_file_send_request__with_destination__invokes_renderer_with_content_and_destination(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """UploadFile invokes renderer with STORE_FILE opcode, encoded content, and destination when provided."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, RENDERED_UPLOAD_PAYLOAD)

        dto = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)
        command = UploadFile(dto)

        command.send_request(test_session)

        expected_b64 = util.convert_to_base64(TEST_BINARY_CONTENT)
        assert dummy_renderer.render_calls == [
            (config.OperationCode.STORE_FILE, (expected_b64, VALID_DESTINATION_PATH)),
        ]
        assert dummy_connection.written == [RENDERED_UPLOAD_PAYLOAD.encode("utf-8")]

    def test_upload_file_send_request__renderer_returns_none__raises_invalid_operation(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """UploadFile raises InvalidOperation when the renderer returns None."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, None)

        dto = UploadFileDTO(source_path=payload_file)
        command = UploadFile(dto)

        with pytest.raises(config.InvalidOperation, match="Failed to generate script data for the file operation."):
            command.send_request(test_session)

    def test_upload_file_send_request__renderer_returns_empty_string__raises_invalid_operation(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """UploadFile raises InvalidOperation when the renderer returns an empty string."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, "")

        dto = UploadFileDTO(source_path=payload_file)
        command = UploadFile(dto)

        with pytest.raises(config.InvalidOperation, match="Failed to generate script data for the file operation."):
            command.send_request(test_session)

    def test_upload_file_read_response__ok_envelope__never_writes_raw_bytes_and_emits_success(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
    ) -> None:
        """UploadFile parses OK:<path>, suppresses raw binary dumps, and reports success."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_connection.incoming_chunks = [b"diagnostic noise\n", b"OK:/remote/tmp/out.bin\n"]

        dto = UploadFileDTO(source_path=payload_file)
        command = UploadFile(dto)

        command.read_response(test_session)

        assert dummy_view.binary_data == []
        assert len(dummy_view.success_messages) == 1
        assert "/remote/tmp/out.bin" in dummy_view.success_messages[0]

    def test_upload_file_lifecycle__without_destination__transmits_and_parses_ok_envelope(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """UploadFile executes complete lifecycle via SessionContext without destination."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, RENDERED_UPLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [b"OK:/remote/tmp/auto.bin\n"]

        dto = UploadFileDTO(source_path=payload_file, destination_path=None)
        command = UploadFile(dto)

        test_session.execute(command)

        expected_b64 = util.convert_to_base64(TEST_BINARY_CONTENT)
        assert dummy_renderer.render_calls == [(config.OperationCode.STORE_FILE, (expected_b64,))]
        assert dummy_connection.written == [RENDERED_UPLOAD_PAYLOAD.encode("utf-8")]
        assert dummy_view.binary_data == []
        assert len(dummy_view.success_messages) == 1
        assert "/remote/tmp/auto.bin" in dummy_view.success_messages[0]

    def test_upload_file_lifecycle__with_destination__transmits_and_confirms_destination(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """UploadFile executes complete lifecycle via SessionContext with destination."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, RENDERED_UPLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [f"OK:{VALID_DESTINATION_PATH}\n".encode()]

        dto = UploadFileDTO(source_path=payload_file, destination_path=VALID_DESTINATION_PATH)
        command = UploadFile(dto)

        test_session.execute(command)

        expected_b64 = util.convert_to_base64(TEST_BINARY_CONTENT)
        assert dummy_renderer.render_calls == [
            (config.OperationCode.STORE_FILE, (expected_b64, VALID_DESTINATION_PATH)),
        ]
        assert dummy_connection.written == [RENDERED_UPLOAD_PAYLOAD.encode("utf-8")]
        assert dummy_view.binary_data == []
        assert len(dummy_view.success_messages) == 1
        assert f"Uploaded {payload_file.name!r} ({len(TEST_BINARY_CONTENT)} bytes) to {VALID_DESTINATION_PATH!r}." in dummy_view.success_messages[0]

    def test_upload_file_read_response__err_after_16k_noise__raises_sanitized_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
    ) -> None:
        """UploadFile inspects the full bounded response so ERR: past 8 KiB is never missed."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        noise = b"x" * 16384 + b"\n"
        dummy_connection.incoming_chunks = [noise, b"ERR:permission denied\x1b]52;c;ZXZpbA==\x07\n"]

        command = UploadFile(UploadFileDTO(source_path=payload_file, destination_path="/root/x"))

        with pytest.raises(config.CommandError, match="permission denied") as exc_info:
            command.read_response(test_session)

        assert "\x1b" not in str(exc_info.value)
        assert "\x07" not in str(exc_info.value)
        assert dummy_view.binary_data == []
        assert dummy_view.success_messages == []

    def test_upload_file_read_response__ok_after_16k_noise__succeeds(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
    ) -> None:
        """UploadFile succeeds when OK:<path> arrives after more than 8 KiB of preceding output."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        noise = b"y" * 16384 + b"\n"
        dummy_connection.incoming_chunks = [noise, b"OK:/remote/tmp/late.bin\n"]

        command = UploadFile(UploadFileDTO(source_path=payload_file))
        command.read_response(test_session)

        assert dummy_view.binary_data == []
        assert len(dummy_view.success_messages) == 1
        assert "/remote/tmp/late.bin" in dummy_view.success_messages[0]

    @pytest.mark.parametrize(
        "malformed_chunk",
        [
            b"[py_socket error] PermissionError: denied\n",
            b"[shell_socket error] failed to store file\n",
            b"plain text without envelope\n",
            b"",
        ],
    )
    def test_upload_file_read_response__missing_status_envelope__raises_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        malformed_chunk: bytes,
    ) -> None:
        """UploadFile rejects responses lacking a neutral OK:/ERR: status envelope."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_connection.incoming_chunks = [malformed_chunk] if malformed_chunk else []

        command = UploadFile(UploadFileDTO(source_path=payload_file, destination_path="/root/x"))

        with pytest.raises(config.CommandError):
            command.read_response(test_session)

        assert dummy_view.binary_data == []
        assert dummy_view.success_messages == []

    def test_upload_file_read_response__oversized_response__closes_connection_and_raises(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """UploadFile closes the connection and raises CommandError when response exceeds 64 KiB."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dummy_connection.incoming_chunks = [b"z" * (65 * 1024)]

        command = UploadFile(UploadFileDTO(source_path=payload_file))

        with pytest.raises(config.CommandError, match="exceeds maximum"):
            command.read_response(test_session)

        assert dummy_connection.is_closed is True

    def test_upload_file_init__bool_max_bytes_on_base_file_command__raises_type_error(self, tmp_path: Path) -> None:
        """BaseFileCommand rejects boolean max_bytes values with TypeError."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(TEST_BINARY_CONTENT)
        dto = UploadFileDTO(source_path=payload_file)

        with pytest.raises(TypeError, match="integer"):
            BaseFileCommand(dto, opcode=config.OperationCode.STORE_FILE, max_bytes=True)

    def test_upload_file__concurrent_file_size_change_after_send__reports_exact_uploaded_byte_length(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
        dummy_view: testing.DummyView,
    ) -> None:
        """UploadFile reports the exact byte count loaded for transmission, immune to post-load file changes."""

        payload_file = tmp_path / "payload.bin"
        payload_file.write_bytes(b"1234567")
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, RENDERED_UPLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [b"OK:/remote/tmp/file\n"]

        dto = UploadFileDTO(source_path=payload_file)
        command = UploadFile(dto)
        command.send_request(test_session)

        payload_file.write_bytes(b"1234567-extended-later")
        command.read_response(test_session)

        assert len(dummy_view.success_messages) == 1
        assert "(7 bytes)" in dummy_view.success_messages[0]

    def test_upload_file_lifecycle__kilobyte_payload__reports_human_readable_size(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
        dummy_view: testing.DummyView,
    ) -> None:
        """UploadFile appends a binary unit summary when uploaded size is at least 1 KiB."""

        payload_file = tmp_path / "two_kib.bin"
        payload_file.write_bytes(b"B" * 2048)
        dummy_renderer.set_rendered_command(config.OperationCode.STORE_FILE, RENDERED_UPLOAD_PAYLOAD)
        dummy_connection.incoming_chunks = [b"OK:/remote/tmp/two_kib.bin\n"]

        test_session.execute(UploadFile(UploadFileDTO(source_path=payload_file)))

        assert len(dummy_view.success_messages) == 1
        assert "(2048 bytes, 2.0 KiB)" in dummy_view.success_messages[0]
