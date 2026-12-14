"""Tests for the public exports of declusor.command."""

from declusor import command


class TestCommandExports:
    """Verify the canonical public command API."""

    def test_command_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public command symbol is exported and accessible."""

        expected = [
            "CommandError",
            "CommandValidationError",
            "DownloadFile",
            "DownloadFileDTO",
            "EvaluateCode",
            "EvaluateCodeDTO",
            "ExecuteCommand",
            "ExecuteCommandDTO",
            "ExecuteFile",
            "ExecuteFileDTO",
            "GetInfo",
            "GetInfoDTO",
            "InvalidOperation",
            "LaunchShell",
            "LaunchShellDTO",
            "LoadModule",
            "LoadModuleDTO",
            "UploadFile",
            "UploadFileDTO",
        ]

        assert sorted(command.__all__) == sorted(expected)
        for symbol in expected:
            assert symbol in dir(command), f"declusor.command is missing export: {symbol}"
            assert not symbol.startswith("_")
