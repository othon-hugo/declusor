"""Tests for the public exports of declusor.util."""

from declusor import util


class TestUtilExports:
    """Verify the canonical public utility API."""

    def test_util_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public utility symbol is exported and accessible."""

        expected = [
            "ArgumentDefinitions",
            "BinaryWriter",
            "CommandRunner",
            "ParsedCommandArguments",
            "Parser",
            "Task",
            "TaskEvent",
            "TaskHandler",
            "TaskLock",
            "TaskPool",
            "build_command_parser",
            "build_osc52_sequence",
            "convert_base64_to_bytes",
            "convert_bytes_to_hex",
            "convert_to_base64",
            "convert_to_bytes",
            "copy_to_clipboard",
            "default_command_runner",
            "encoded_base64_length",
            "ensure_file_exists",
            "extract_filename",
            "find_extension_entry",
            "format_duration",
            "format_endpoint",
            "format_key_value_lines",
            "format_sections",
            "format_template",
            "format_titled_section",
            "generate_nonce",
            "get_clipboard_commands",
            "hash_sha256",
            "import_extension_from_file",
            "lang",
            "load_file",
            "parse_command_arguments",
            "parse_status_envelope",
            "quote",
            "resolve_destination_path",
            "save_file",
            "validate_file_extension",
            "validate_file_relative",
            "validate_safe_path_string",
            "xor_bytes",
        ]

        assert sorted(util.__all__) == sorted(expected)
        assert len(util.__all__) == len(expected)
        for symbol in expected:
            assert symbol in dir(util), f"declusor.util is missing export: {symbol}"
            assert not symbol.startswith("_")
