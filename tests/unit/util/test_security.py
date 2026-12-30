"""Unit tests for the security utility functions."""

import re
from collections.abc import Generator
from pathlib import Path

import pytest

from declusor.util import security


class TestValidateFileExtension:
    """Tests for validate_file_extension."""

    def test_validate_file_extension__matching_extension_str__returns_true(self) -> None:
        """Verify str path with matching extension returns True."""

        assert security.validate_file_extension("script.py", [".py", ".sh"]) is True

    def test_validate_file_extension__matching_extension_path__returns_true(self) -> None:
        """Verify Path object with matching extension returns True."""

        assert security.validate_file_extension(Path("/tmp/script.sh"), [".sh"]) is True

    def test_validate_file_extension__uppercase_file_extension__returns_true(self) -> None:
        """Verify case-insensitivity when file has uppercase extension."""

        assert security.validate_file_extension("DOCUMENT.PDF", [".pdf"]) is True

    def test_validate_file_extension__uppercase_allowed_extension__returns_true(self) -> None:
        """Verify case-insensitivity when allowed list has uppercase extension."""

        assert security.validate_file_extension("script.py", [".PY"]) is True

    def test_validate_file_extension__unallowed_extension__returns_false(self) -> None:
        """Verify unallowed extension returns False."""

        assert security.validate_file_extension("script.rb", [".py", ".sh"]) is False

    def test_validate_file_extension__no_extension_when_empty_extension_not_allowed__returns_false(self) -> None:
        """Verify file without extension returns False when empty string not in allowed list."""

        assert security.validate_file_extension("Makefile", [".py", ".sh"]) is False

    def test_validate_file_extension__no_extension_when_empty_extension_allowed__returns_true(self) -> None:
        """Verify file without extension returns True when empty string is allowed."""

        assert security.validate_file_extension("Makefile", ["", ".sh"]) is True

    def test_validate_file_extension__empty_allowed_extensions__returns_false(self) -> None:
        """Verify empty allowed extensions collection always returns False."""

        assert security.validate_file_extension("script.py", []) is False

    def test_validate_file_extension__multi_dot_filename_matches_last_suffix__returns_true(self) -> None:
        """Verify multi-dot filename suffix matches against the final extension."""

        assert security.validate_file_extension("archive.tar.gz", [".gz"]) is True

    def test_validate_file_extension__multi_dot_filename_compound_suffix_not_matched__returns_false(self) -> None:
        """Verify compound suffix without dot splitting does not match single suffix."""

        assert security.validate_file_extension("archive.tar.gz", [".tar.gz"]) is False

    def test_validate_file_extension__allowed_extension_without_leading_dot__returns_false(self) -> None:
        """Verify allowed extension lacking leading dot does not match dotted suffix."""

        assert security.validate_file_extension("script.py", ["py"]) is False

    def test_validate_file_extension__generator_allowed_extensions__returns_true(self) -> None:
        """Verify non-collection generator iterable is accepted for allowed extensions."""

        def ext_gen() -> Generator[str, None, None]:
            yield ".py"
            yield ".sh"

        assert security.validate_file_extension("script.py", ext_gen()) is True


class TestValidateFileRelative:
    """Tests for validate_file_relative."""

    def test_validate_file_relative__direct_child__returns_true(self, tmp_path: Path) -> None:
        """Verify direct child file inside base directory returns True."""

        child = tmp_path / "child.txt"
        child.touch()

        assert security.validate_file_relative(child, tmp_path) is True

    def test_validate_file_relative__nested_child__returns_true(self, tmp_path: Path) -> None:
        """Verify deeply nested file inside base directory returns True."""

        nested = tmp_path / "sub" / "deep" / "file.txt"
        nested.parent.mkdir(parents=True)
        nested.touch()

        assert security.validate_file_relative(nested, tmp_path) is True

    def test_validate_file_relative__base_dir_itself__returns_true(self, tmp_path: Path) -> None:
        """Verify base directory path evaluated against itself returns True."""

        assert security.validate_file_relative(tmp_path, tmp_path) is True

    def test_validate_file_relative__string_arguments__returns_true(self, tmp_path: Path) -> None:
        """Verify string paths are accepted and validated correctly."""

        child = tmp_path / "child.txt"
        child.touch()

        assert security.validate_file_relative(str(child), str(tmp_path)) is True

    def test_validate_file_relative__outside_sibling_path__returns_false(self, tmp_path: Path) -> None:
        """Verify unrelated path outside base directory returns False."""

        base = tmp_path / "sandbox"
        base.mkdir()
        outside = tmp_path / "other" / "file.txt"

        assert security.validate_file_relative(outside, base) is False

    def test_validate_file_relative__parent_traversal_escape__returns_false(self, tmp_path: Path) -> None:
        """Verify dot-dot traversal escaping base directory returns False."""

        base = tmp_path / "sandbox"
        base.mkdir()
        traversal = base / ".." / "other.txt"

        assert security.validate_file_relative(traversal, base) is False

    def test_validate_file_relative__internal_traversal_remaining_inside__returns_true(self, tmp_path: Path) -> None:
        """Verify traversal containing dot-dot that remains within base directory returns True."""

        base = tmp_path / "sandbox"
        sub = base / "sub"
        sub.mkdir(parents=True)
        internal = sub / ".." / "sub" / "file.txt"

        assert security.validate_file_relative(internal, base) is True

    def test_validate_file_relative__symlink_escaping_base_dir__returns_false(self, tmp_path: Path) -> None:
        """Verify symlink inside base directory pointing outside resolves and returns False."""

        base = tmp_path / "sandbox"
        base.mkdir()
        outside = tmp_path / "outside.txt"
        outside.touch()

        link_inside = base / "escape_link"
        link_inside.symlink_to(outside)

        assert security.validate_file_relative(link_inside, base) is False

    def test_validate_file_relative__symlink_entering_base_dir__returns_true(self, tmp_path: Path) -> None:
        """Verify symlink outside base directory pointing inside resolves and returns True."""

        base = tmp_path / "sandbox"
        base.mkdir()
        inside = base / "target.txt"
        inside.touch()

        outside_link = tmp_path / "outside_link"
        outside_link.symlink_to(inside)

        assert security.validate_file_relative(outside_link, base) is True


class TestGenerateNonce:
    """Tests for generate_nonce."""

    def test_generate_nonce__default_nbytes__returns_32_character_hex_string(self) -> None:
        """Verify default call produces a 32-character hexadecimal string."""

        token = security.generate_nonce()

        assert len(token) == 32

    def test_generate_nonce__custom_nbytes__returns_proportional_hex_string(self) -> None:
        """Verify custom nbytes produces a string of length 2 * nbytes."""

        token = security.generate_nonce(nbytes=8)

        assert len(token) == 16

    def test_generate_nonce__zero_nbytes__raises_value_error(self) -> None:
        """Verify zero nbytes raises ValueError."""

        with pytest.raises(ValueError, match="nbytes must be positive"):
            security.generate_nonce(nbytes=0)

    def test_generate_nonce__negative_nbytes__raises_value_error(self) -> None:
        """Verify negative nbytes raises ValueError."""

        with pytest.raises(ValueError, match="nbytes must be positive"):
            security.generate_nonce(nbytes=-1)

    def test_generate_nonce__character_set__contains_only_lowercase_hex_digits(self) -> None:
        """Verify generated token strictly matches hexadecimal lowercase characters."""

        token = security.generate_nonce(nbytes=32)

        assert re.fullmatch(r"[0-9a-f]{64}", token) is not None

    def test_generate_nonce__repeated_calls__produces_distinct_values(self) -> None:
        """Verify successive invocations generate unique nonces."""

        token_a = security.generate_nonce()
        token_b = security.generate_nonce()

        assert token_a != token_b


class TestValidateSafePathString:
    """Tests for validate_safe_path_string."""

    def test_validate_safe_path_string__valid_padded_path__strips_whitespace(self) -> None:
        """Valid paths are trimmed and returned unchanged."""

        assert security.validate_safe_path_string("  /tmp/report.bin \t ") == "/tmp/report.bin"

    def test_validate_safe_path_string__empty_or_whitespace__raises_value_error(self) -> None:
        """Empty or whitespace-only paths raise ValueError."""

        with pytest.raises(ValueError, match="Remote path cannot be empty."):
            security.validate_safe_path_string("   \t\n ", label="Remote path")

    def test_validate_safe_path_string__null_byte__raises_value_error(self) -> None:
        """Paths containing null bytes raise ValueError."""

        with pytest.raises(ValueError, match="cannot contain null bytes"):
            security.validate_safe_path_string("/tmp/bad\x00path")

    def test_validate_safe_path_string__control_char__raises_value_error(self) -> None:
        """Paths containing ASCII control characters raise ValueError."""

        with pytest.raises(ValueError, match="cannot contain control characters"):
            security.validate_safe_path_string("/tmp/bad\npath")


class TestNetworkAndCryptoValidators:
    """Tests for string, host, port, timeout, key, HMAC, and constant-time comparison helpers."""

    def test_validate_non_empty_string__valid_and_invalid(self) -> None:
        """Strip valid strings and reject non-strings or blank input."""

        assert security.validate_non_empty_string("  ok  ") == "ok"

        with pytest.raises(TypeError, match="must be a string"):
            security.validate_non_empty_string(123)  # type: ignore[arg-type]

        with pytest.raises(ValueError, match="cannot be empty"):
            security.validate_non_empty_string("   \t ")

    def test_validate_host__valid_and_injection_chars(self) -> None:
        """Accept clean host/IP literals and reject path traversal, brackets, invalid IPv6, and metacharacters."""

        assert security.validate_host(" 127.0.0.1 ") == "127.0.0.1"
        assert security.validate_host("localhost") == "localhost"
        assert security.validate_host("c2.internal.local") == "c2.internal.local"
        assert security.validate_host("::1") == "::1"
        assert security.validate_host("::") == "::"

        for bad in (
            "",
            "127.0.0.1 80",
            "bad\nhost",
            "host;id",
            "host$(x)",
            "a'b",
            'a"b',
            "127.0.0.1/9999",
            "../../tmp/x",
            "host!bang",
            "[::1]",
            "-leading",
            "a..b",
            "2001:::1",
        ):
            with pytest.raises(ValueError):
                security.validate_host(bad)

    def test_validate_port__bounds_and_bool_rejection(self) -> None:
        """Validate port integer range and reject booleans and non-integers."""

        assert security.validate_port(0) == 0
        assert security.validate_port(4444) == 4444
        assert security.validate_port(65535) == 65535

        with pytest.raises(TypeError, match="must be an integer"):
            security.validate_port(True)

        with pytest.raises(TypeError, match="must be an integer"):
            security.validate_port("4444")  # type: ignore[arg-type]

        for bad in (-1, 65536):
            with pytest.raises(ValueError, match="must be between"):
                security.validate_port(bad)

    def test_validate_timeout__finite_bounds_and_allow_zero(self) -> None:
        """Validate finite timeout values, allow_zero behavior, and reject booleans/NaN/inf."""

        assert security.validate_timeout(1.5) == 1.5
        assert security.validate_timeout(0, allow_zero=True) == 0.0

        with pytest.raises(TypeError, match="must be a finite number"):
            security.validate_timeout(False)

        for bad in (float("nan"), float("inf"), float("-inf"), -0.1, 0.0):
            with pytest.raises(ValueError):
                security.validate_timeout(bad)

        with pytest.raises(ValueError, match="non-negative"):
            security.validate_timeout(-0.5, allow_zero=True)

    def test_validate_non_empty_key__str_bytes_and_invalid(self) -> None:
        """Encode string keys as UTF-8, accept non-empty bytes, and reject empty or wrong types."""

        assert security.validate_non_empty_key("secret") == b"secret"
        assert security.validate_non_empty_key(b"\x01\x02") == b"\x01\x02"

        with pytest.raises(TypeError, match="must be str or bytes"):
            security.validate_non_empty_key(42)  # type: ignore[arg-type]

        for bad in ("", b""):
            with pytest.raises(ValueError, match="cannot be empty"):
                security.validate_non_empty_key(bad)

    def test_compute_hmac_sha256_and_constant_time_equals(self) -> None:
        """Compute deterministic 32-byte HMAC-SHA256 digests and compare in constant time."""

        digest_a = security.compute_hmac_sha256(b"key", b"part1", b"part2")
        digest_b = security.compute_hmac_sha256(b"key", b"part1part2")
        digest_c = security.compute_hmac_sha256(b"other", b"part1part2")

        assert len(digest_a) == 32
        assert security.constant_time_equals(digest_a, digest_b) is True
        assert security.constant_time_equals(digest_a, digest_c) is False

        with pytest.raises(ValueError, match="HMAC key cannot be empty"):
            security.compute_hmac_sha256(b"", b"data")

    def test_validate_safe_path_and_host__del_and_c1_control_chars__raises_value_error(self) -> None:
        """Reject ASCII DEL (0x7F) and Unicode C1 control chars (0x80-0x9F) in paths and hosts."""

        for bad in ("/tmp/a\x7fb", "/tmp/a\x85b", "/tmp/a\x9b[31mb"):
            with pytest.raises(ValueError, match="control characters"):
                security.validate_safe_path_string(bad)

        for bad_host in ("host\x7f", "host\x85", "host\x9b"):
            with pytest.raises(ValueError, match="control characters"):
                security.validate_host(bad_host)

    def test_generate_nonce__bool_or_non_int__raises_type_error(self) -> None:
        """Reject bool and non-integer nbytes values with TypeError."""

        with pytest.raises(TypeError, match="integer"):
            security.generate_nonce(True)

        with pytest.raises(TypeError, match="integer"):
            security.generate_nonce(16.0)  # type: ignore[arg-type]

    def test_sanitize_terminal_text__strips_ansi_osc52_and_c1_controls(self) -> None:
        """Strip full ANSI/OSC/CSI/C1 escape sequences so untrusted text cannot inject terminal commands."""

        raw = "ok\x1b]52;c;ZXZpbA==\x07\x9b31merr\x7f\r\n"
        cleaned = security.sanitize_terminal_text(raw)

        assert cleaned == "okerr"

        st_osc = "\x1b]52;c;ZXZpbA==\x1b\\denied"
        assert security.sanitize_terminal_text(st_osc) == "denied"

    def test_sanitize_terminal_stream__strips_dangerous_escapes_and_preserves_sgr_and_utf8(self) -> None:
        """Strip OSC/DCS/APC/PM/SOS, non-SGR CSI, C1 controls, and C0/DEL while preserving SGR and UTF-8."""

        assert security.sanitize_terminal_stream(b"ok\x1b]52;c;ZXZpbA==\x07\n") == b"ok\n"
        assert security.sanitize_terminal_stream(b"\x1b]52;c;ZXZpbA==\x1b\\") == b""
        assert security.sanitize_terminal_stream(b"a\x1bP1$r\x1b\\b\x1b_apc\x1b\\c\x1b^pm\x1b\\d\x1bXsos\x1b\\e") == b"abcde"
        assert security.sanitize_terminal_stream(b"\x1b[2J\x1b[6nhello\n") == b"hello\n"
        assert security.sanitize_terminal_stream("\x9d52;c;abc\x9c".encode()) == b""
        assert security.sanitize_terminal_stream(b"a\x00b\x07c\x08d\x7fe\t\r\n") == b"abcde\t\r\n"
        assert security.sanitize_terminal_stream(b"\x1b[32mgreen\x1b[0m\n") == b"\x1b[32mgreen\x1b[0m\n"

        utf8_sample = "— € ç ã\n".encode()
        assert security.sanitize_terminal_stream(utf8_sample) == utf8_sample
