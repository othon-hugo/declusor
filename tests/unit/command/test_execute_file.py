"""Unit tests for ExecuteFileDTO and ExecuteFile in declusor.command.execute_file."""

from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Final

import pytest

from declusor import config, contract, testing, util
from declusor.command.base import BaseFileCommand
from declusor.command.execute_file import ExecuteFile, ExecuteFileDTO

# [Constants & Invariants]

TEST_SCRIPT_CONTENT: Final[bytes] = b"#!/bin/sh\necho 'running test script'\n"
TEST_BINARY_CONTENT: Final[bytes] = b"\x00\x01\x02\x03\x04\xfe\xff"
RENDERED_EXEC_PAYLOAD: Final[str] = "rendered_exec_script_payload"


class TestExecuteFileDTO:
    """Tests verifying ExecuteFileDTO validation, path resolution, immutability, and equality invariants."""

    def test_execute_file_dto_init__valid_path_instance__normalizes_to_resolved_path(self, tmp_path: Path) -> None:
        """ExecuteFileDTO accepts a valid existing Path instance and normalizes to a resolved Path."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)

        dto = ExecuteFileDTO(source_path=script_file)

        assert isinstance(dto.source_path, Path)
        assert dto.source_path == script_file.resolve()

    def test_execute_file_dto_init__valid_str_path__normalizes_to_resolved_path(self, tmp_path: Path) -> None:
        """ExecuteFileDTO accepts a valid existing string file path and normalizes to a resolved Path."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)

        dto = ExecuteFileDTO(source_path=str(script_file))

        assert isinstance(dto.source_path, Path)
        assert dto.source_path == script_file.resolve()

    def test_execute_file_dto_init__relative_path__normalizes_to_resolved_path(
        self,
        tmp_path: Path,
    ) -> None:
        """ExecuteFileDTO normalizes relative file paths to absolute resolved Paths."""

        script_file = tmp_path / "local_script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)

        dto = ExecuteFileDTO(source_path=Path("local_script.sh"), base_dir=tmp_path)

        assert dto.source_path == script_file.resolve()
        assert dto.source_path.is_absolute()

    def test_execute_file_dto_init__missing_file__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """ExecuteFileDTO rejects a non-existent file path with StorageValidationError."""

        missing_file = tmp_path / "nonexistent.sh"

        with pytest.raises(config.StorageValidationError) as exc_info:
            ExecuteFileDTO(source_path=missing_file)

        assert isinstance(exc_info.value, config.StorageError)
        assert "does not exist" in str(exc_info.value)

    def test_execute_file_dto_init__directory_path__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """ExecuteFileDTO rejects a directory path with StorageValidationError."""

        directory_path = tmp_path / "scripts_dir"
        directory_path.mkdir()

        with pytest.raises(config.StorageValidationError) as exc_info:
            ExecuteFileDTO(source_path=directory_path)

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
    def test_execute_file_dto_init__empty_or_whitespace__raises_command_validation_error(
        self,
        invalid_path: str,
    ) -> None:
        """ExecuteFileDTO rejects empty or whitespace-only paths with CommandValidationError."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            ExecuteFileDTO(source_path=invalid_path)

        assert exc_info.value.field == "source_path"
        assert exc_info.value.value == invalid_path
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "File path cannot be empty." in str(exc_info.value)

    @pytest.mark.parametrize(
        "invalid_path",
        [
            "/tmp/script\x00.sh",
            "test\x00_exec.sh",
        ],
    )
    def test_execute_file_dto_init__null_bytes__raises_command_validation_error(
        self,
        invalid_path: str,
    ) -> None:
        """ExecuteFileDTO rejects file paths containing null bytes with CommandValidationError."""

        with pytest.raises(config.CommandValidationError) as exc_info:
            ExecuteFileDTO(source_path=invalid_path)

        assert exc_info.value.field == "source_path"
        assert exc_info.value.value == invalid_path
        assert isinstance(exc_info.value, config.DeclusorException)
        assert isinstance(exc_info.value, config.CommandError)
        assert "File path cannot contain null bytes." in str(exc_info.value)

    def test_execute_file_dto_immutability__reassign_attribute__raises_frozen_instance_error(
        self,
        tmp_path: Path,
    ) -> None:
        """ExecuteFileDTO is frozen and raises FrozenInstanceError on attribute reassignment."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)

        dto = ExecuteFileDTO(source_path=script_file)

        with pytest.raises(FrozenInstanceError):
            dto.source_path = tmp_path / "other.sh"  # type: ignore[misc]

    def test_execute_file_dto_equality__identical_paths__evaluates_equal(self, tmp_path: Path) -> None:
        """ExecuteFileDTO instances with identical resolved paths compare equal."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)

        dto_first = ExecuteFileDTO(source_path=script_file)
        dto_second = ExecuteFileDTO(source_path=str(script_file))

        assert dto_first == dto_second
        assert hash(dto_first) == hash(dto_second)

    def test_execute_file_dto_equality__different_paths__evaluates_unequal(self, tmp_path: Path) -> None:
        """ExecuteFileDTO instances with different paths compare unequal."""

        file_first = tmp_path / "script_1.sh"
        file_first.write_bytes(TEST_SCRIPT_CONTENT)
        file_second = tmp_path / "script_2.sh"
        file_second.write_bytes(TEST_SCRIPT_CONTENT)

        dto_first = ExecuteFileDTO(source_path=file_first)
        dto_second = ExecuteFileDTO(source_path=file_second)

        assert dto_first != dto_second


class TestExecuteFile:
    """Tests verifying ExecuteFile request transmission, opcode binding, error handling, and streaming."""

    def test_execute_file_inheritance__subclasses_base_file_command(self) -> None:
        """ExecuteFile inherits from BaseFileCommand parameterized with ExecuteFileDTO."""

        assert issubclass(ExecuteFile, BaseFileCommand)

    def test_execute_file_init__sets_exec_file_opcode(self, tmp_path: Path) -> None:
        """ExecuteFile initializes with the EXEC_FILE operation code."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)

        dto = ExecuteFileDTO(source_path=script_file)
        command = ExecuteFile(dto)

        assert command._opcode == config.OperationCode.EXEC_FILE

    def test_execute_file_send_request__successful_render__reads_encodes_and_transmits(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """ExecuteFile reads file content, converts to base64, renders payload, and transmits to connection."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.EXEC_FILE, RENDERED_EXEC_PAYLOAD)

        dto = ExecuteFileDTO(source_path=script_file)
        command = ExecuteFile(dto)

        command.send_request(test_session)

        expected_b64 = util.convert_to_base64(TEST_SCRIPT_CONTENT)
        assert dummy_renderer.render_calls == [(config.OperationCode.EXEC_FILE, (expected_b64,))]
        assert dummy_connection.written == [RENDERED_EXEC_PAYLOAD.encode("utf-8")]

    def test_execute_file_send_request__renderer_returns_none__raises_invalid_operation(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """ExecuteFile raises InvalidOperation when the renderer returns None."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.EXEC_FILE, None)

        dto = ExecuteFileDTO(source_path=script_file)
        command = ExecuteFile(dto)

        with pytest.raises(config.InvalidOperation, match="Failed to generate script data for the file operation."):
            command.send_request(test_session)

    def test_execute_file_send_request__renderer_returns_empty_string__raises_invalid_operation(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """ExecuteFile raises InvalidOperation when the renderer returns an empty string."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.EXEC_FILE, "")

        dto = ExecuteFileDTO(source_path=script_file)
        command = ExecuteFile(dto)

        with pytest.raises(config.InvalidOperation, match="Failed to generate script data for the file operation."):
            command.send_request(test_session)

    def test_execute_file_read_response__stream_chunks__forwards_all_chunks_to_view(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
    ) -> None:
        """ExecuteFile forwards streamed output chunks from connection to view."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)
        stream_chunks = [b"script output line 1\n", b"script output line 2\n"]
        dummy_connection.incoming_chunks = stream_chunks

        dto = ExecuteFileDTO(source_path=script_file)
        command = ExecuteFile(dto)

        command.read_response(test_session)

        assert dummy_view.binary_data == stream_chunks

    def test_execute_file_lifecycle__via_session_execute__transmits_and_streams_chunks(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_view: testing.DummyView,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """ExecuteFile executes complete lifecycle via SessionContext, transmitting payload and streaming output."""

        script_file = tmp_path / "script.sh"
        script_file.write_bytes(TEST_SCRIPT_CONTENT)
        dummy_renderer.set_rendered_command(config.OperationCode.EXEC_FILE, RENDERED_EXEC_PAYLOAD)
        stream_chunks = [b"execution chunk 1\n", b"execution chunk 2\n"]
        dummy_connection.incoming_chunks = stream_chunks

        dto = ExecuteFileDTO(source_path=script_file)
        command = ExecuteFile(dto)

        test_session.execute(command)

        expected_b64 = util.convert_to_base64(TEST_SCRIPT_CONTENT)
        assert dummy_renderer.render_calls == [(config.OperationCode.EXEC_FILE, (expected_b64,))]
        assert dummy_connection.written == [RENDERED_EXEC_PAYLOAD.encode("utf-8")]
        assert dummy_view.binary_data == stream_chunks
