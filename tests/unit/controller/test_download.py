"""Unit tests for DownloadArguments and call_download in declusor.controller.download."""

from pathlib import Path
from typing import is_typeddict

import pytest

from declusor import config, contract, testing, util
from declusor.controller import download as download_module


class TestDownloadArguments:
    """Tests verifying DownloadArguments TypedDict invariants and contract compliance."""

    def test_download_arguments__is_typeddict(self) -> None:
        """DownloadArguments is a valid TypedDict type."""

        assert is_typeddict(download_module.DownloadArguments)

    def test_download_arguments__declares_expected_fields(self) -> None:
        """DownloadArguments specifies filepath and destination annotations."""

        annotations = download_module.DownloadArguments.__annotations__

        assert "filepath" in annotations
        assert annotations["filepath"] is str
        assert "destination" in annotations


class TestDownloadController:
    """Tests verifying call_download argument parsing, command dispatch, and error propagation."""

    def test_call_download__filepath_and_destination__saves_file_and_returns_continue(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
        dummy_view: testing.DummyView,
    ) -> None:
        """call_download dispatches DownloadFile, saves decoded bytes, and returns CONTINUE."""

        payload = b"downloaded-binary-payload\x00\xff"
        dest = tmp_path / "received.bin"
        encoded = util.convert_to_base64(payload)
        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, "rendered_download")
        dummy_connection.incoming_chunks = [f"OK:{encoded}\n".encode("ascii")]

        req = testing.create_dummy_controller_request(
            f"/etc/hostname {dest}",
            download_module.DownloadArguments,
        )

        result = download_module.call_download(test_session, req)

        assert isinstance(result, contract.ControllerResult)
        assert result.action == contract.ControllerAction.CONTINUE
        assert dummy_connection.written == [b"rendered_download"]
        assert dummy_renderer.render_calls == [(config.OperationCode.READ_FILE, ("/etc/hostname",))]
        assert dest.read_bytes() == payload
        assert dummy_view.binary_data == []
        assert len(dummy_view.success_messages) == 1

    def test_call_download__quoted_paths_with_spaces__parses_and_downloads_correctly(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """call_download supports quoted remote and local paths containing spaces."""

        dest_dir = tmp_path / "my downloads"
        dest_dir.mkdir()
        dest_file = dest_dir / "my report.txt"
        encoded = util.convert_to_base64(b"spaced content")
        dummy_renderer.set_rendered_command(config.OperationCode.READ_FILE, "rendered_spaced")
        dummy_connection.incoming_chunks = [f"OK:{encoded}\n".encode("ascii")]

        req = testing.create_dummy_controller_request(
            f'"/var/log/my report.txt" "{dest_file}"',
            download_module.DownloadArguments,
        )

        result = download_module.call_download(test_session, req)

        assert result.action == contract.ControllerAction.CONTINUE
        assert dummy_renderer.render_calls == [(config.OperationCode.READ_FILE, ("/var/log/my report.txt",))]
        assert dest_file.read_bytes() == b"spaced content"

    def test_call_download__empty_request_line__raises_parser_error(
        self,
        test_session: contract.SessionContext,
    ) -> None:
        """call_download raises ParserError when filepath argument is omitted."""

        req = testing.create_dummy_controller_request("", download_module.DownloadArguments)

        with pytest.raises(config.ParserError):
            download_module.call_download(test_session, req)

    def test_call_download__whitespace_only_request_line__raises_parser_error(
        self,
        test_session: contract.SessionContext,
    ) -> None:
        """call_download raises ParserError when request line consists only of whitespace."""

        req = testing.create_dummy_controller_request("   \t  \n  ", download_module.DownloadArguments)

        with pytest.raises(config.ParserError):
            download_module.call_download(test_session, req)

    def test_call_download__destination_with_control_characters__raises_command_validation_error(
        self,
        test_session: contract.SessionContext,
    ) -> None:
        """call_download propagates CommandValidationError when destination contains illegal control characters."""

        req = testing.create_dummy_controller_request(
            '/etc/hosts "/local/\x01invalid"',
            download_module.DownloadArguments,
        )

        with pytest.raises(config.CommandValidationError) as exc_info:
            download_module.call_download(test_session, req)

        assert exc_info.value.field == "destination"
        assert "\x01" in str(exc_info.value.value)

    def test_call_download__remote_error_envelope__propagates_command_error(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """call_download propagates domain CommandError when remote target fails to read file."""

        dest = tmp_path / "missing.bin"
        dummy_connection.incoming_chunks = [b"ERR:permission denied\n"]
        req = testing.create_dummy_controller_request(
            f"/root/secret {dest}",
            download_module.DownloadArguments,
        )

        with pytest.raises(config.CommandError, match="permission denied"):
            download_module.call_download(test_session, req)

        assert not dest.exists()

    def test_call_download__connection_write_failure__propagates_exception(
        self,
        tmp_path: Path,
        test_session: contract.SessionContext,
        dummy_connection: testing.DummyConnection,
    ) -> None:
        """call_download propagates transport connection errors without swallowing them."""

        dest = tmp_path / "out.bin"
        dummy_connection.write_error = config.ConnectionError("Download transport failure")
        req = testing.create_dummy_controller_request(
            f"/etc/hosts {dest}",
            download_module.DownloadArguments,
        )

        with pytest.raises(config.ConnectionError, match="Download transport failure"):
            download_module.call_download(test_session, req)
