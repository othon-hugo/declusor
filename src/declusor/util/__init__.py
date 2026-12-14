"""Utility package providing stateless helpers, encoding, concurrency, and parsing tools."""

from . import (
    lang,
)
from .abstract import (
    BinaryWriter,
)
from .clipboard import (
    CommandRunner,
    build_osc52_sequence,
    copy_to_clipboard,
    default_command_runner,
    get_clipboard_commands,
)
from .concurrency import (
    Task,
    TaskEvent,
    TaskHandler,
    TaskLock,
    TaskPool,
)
from .encoding import (
    convert_base64_to_bytes,
    convert_bytes_to_hex,
    convert_to_base64,
    convert_to_bytes,
    encoded_base64_length,
    format_template,
    hash_sha256,
    quote,
    xor_bytes,
)
from .extension import (
    find_extension_entry,
    import_extension_from_file,
)
from .formatting import (
    format_duration,
    format_endpoint,
    format_key_value_lines,
    format_sections,
    format_titled_section,
)
from .parsing import (
    ArgumentDefinitions,
    ParsedCommandArguments,
    Parser,
    build_command_parser,
    parse_command_arguments,
    parse_status_envelope,
)
from .security import (
    generate_nonce,
    validate_file_extension,
    validate_file_relative,
    validate_safe_path_string,
)
from .storage import (
    ensure_file_exists,
    extract_filename,
    load_file,
    resolve_destination_path,
    save_file,
)

__all__ = [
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
