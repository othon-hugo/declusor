"""Tests for the public exports of declusor.util."""

from declusor import util


class TestUtilExports:
    """Verify the canonical public utility API."""

    def test_util_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public utility symbol is exported and accessible."""

        expected = [
            "EPHEMERAL_EOF_PREFIX",
            "EPHEMERAL_EOF_SUFFIX",
            "LENGTH_PREFIX_FORMAT",
            "LENGTH_PREFIX_SIZE",
            "STATUS_ERR_PREFIX",
            "STATUS_OK_PREFIX",
            "TLV_HEADER_FORMAT",
            "TLV_HEADER_SIZE",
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
            "TaskPoolState",
            "build_command_parser",
            "build_osc52_sequence",
            "compute_hmac_sha256",
            "constant_time_equals",
            "convert_base64_to_bytes",
            "convert_to_base64",
            "convert_to_bytes",
            "copy_to_clipboard",
            "decode_hex_bytes",
            "default_command_runner",
            "encoded_base64_length",
            "ensure_file_exists",
            "extract_argument_definitions",
            "extract_filename",
            "find_extension_entry",
            "format_choices",
            "format_duration",
            "format_endpoint",
            "format_ephemeral_delimiter",
            "format_key_value_lines",
            "format_sections",
            "format_status_error",
            "format_status_ok",
            "format_template",
            "format_titled_section",
            "generate_nonce",
            "get_clipboard_commands",
            "hash_sha256",
            "import_extension_from_file",
            "iter_extension_entries",
            "lang",
            "load_file",
            "load_text_file",
            "pack_length_prefixed",
            "pack_tlv_frame",
            "parse_command_arguments",
            "parse_status_envelope",
            "quote",
            "resolve_destination_path",
            "resolve_source_path",
            "sanitize_terminal_stream",
            "sanitize_terminal_text",
            "save_file",
            "split_command_line",
            "unpack_tlv_header",
            "validate_file_extension",
            "validate_file_relative",
            "validate_host",
            "validate_non_empty_key",
            "validate_non_empty_string",
            "validate_null_free",
            "validate_port",
            "validate_safe_path_string",
            "validate_timeout",
            "xor_bytes",
        ]

        assert sorted(util.__all__) == sorted(expected)
        assert len(util.__all__) == len(expected)
        for symbol in expected:
            assert symbol in dir(util), f"declusor.util is missing export: {symbol}"
            assert not symbol.startswith("_")
