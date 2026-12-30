"""Unit tests for neutral status envelope helpers in declusor.sdk.protocol."""

import pytest

from declusor import sdk


class TestSdkStatusProtocol:
    """Verify OK:/ERR: formatting, sanitization, and parsing helpers."""

    def test_format_and_parse_status_ok(self) -> None:
        """Round-trip a successful status envelope."""

        encoded = sdk.format_status_ok("/tmp/out.bin").encode("utf-8")

        assert encoded == b"OK:/tmp/out.bin"
        assert sdk.parse_status_envelope(encoded) == (True, "/tmp/out.bin")

    def test_format_and_parse_status_error__sanitizes_escape_sequences(self) -> None:
        """Sanitize untrusted terminal escape sequences in ERR: status messages."""

        encoded = sdk.format_status_error("denied\x1b]52;c;ZXZpbA==\x07").encode("utf-8")

        assert encoded == b"ERR:denied"
        assert sdk.parse_status_envelope(encoded) == (False, "denied")

    def test_parse_status_envelope__malformed_response__raises_value_error(self) -> None:
        """Raise ValueError when response has no recognized status prefix."""

        with pytest.raises(ValueError, match="Malformed or empty status envelope"):
            sdk.parse_status_envelope(b"unstructured text")
