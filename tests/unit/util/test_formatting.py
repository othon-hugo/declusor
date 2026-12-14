"""Unit tests for pure formatting utilities in declusor.util.formatting."""

from declusor.util import formatting


class TestFormatKeyValueLines:
    """Tests for format_key_value_lines."""

    def test_format_key_value_lines__empty_rows__returns_empty_list(self) -> None:
        """Empty input produces an empty list."""

        assert formatting.format_key_value_lines([]) == []

    def test_format_key_value_lines__mixed_widths__aligns_keys_with_separator(self) -> None:
        """Keys are padded to the widest key length before the separator."""

        rows = [
            ("cat", "Display file contents."),
            ("download", "Fetch remote asset."),
        ]

        assert formatting.format_key_value_lines(rows) == [
            "cat      : Display file contents.",
            "download : Fetch remote asset.",
        ]

    def test_format_key_value_lines__empty_value__omits_separator(self) -> None:
        """Rows with empty values render the bare key without trailing separator or spaces."""

        rows = [
            ("ping", ""),
            ("download", "Fetch remote asset."),
        ]

        assert formatting.format_key_value_lines(rows) == [
            "ping",
            "download : Fetch remote asset.",
        ]


class TestFormatTitledSectionAndSections:
    """Tests for format_titled_section and format_sections."""

    def test_format_titled_section__non_empty_rows__renders_underlined_heading_and_rows(self) -> None:
        """format_titled_section renders title, matching underline, and aligned rows."""

        result = formatting.format_titled_section(
            "Network",
            [("Local", "127.0.0.1:4444"), ("Remote Peer", "10.0.0.5:50000")],
        )

        assert result == "\n".join(
            [
                "Network",
                "-------",
                "Local       : 127.0.0.1:4444",
                "Remote Peer : 10.0.0.5:50000",
            ]
        )

    def test_format_titled_section__empty_rows__returns_empty_string(self) -> None:
        """format_titled_section returns empty string when rows are empty."""

        assert formatting.format_titled_section("Empty", []) == ""

    def test_format_sections__multiple_sections_with_empty__skips_empty_and_joins_with_blank_line(self) -> None:
        """format_sections skips empty sections and separates populated sections with a blank line."""

        result = formatting.format_sections(
            [
                ("One", [("A", "1")]),
                ("Skipped", []),
                ("Two", [("B", "2")]),
            ]
        )

        assert result == "One\n---\nA : 1\n\nTwo\n---\nB : 2"


class TestFormatDuration:
    """Tests for format_duration."""

    def test_format_duration__sub_day_seconds__formats_hh_mm_ss(self) -> None:
        """Durations under 24 hours format as zero-padded HH:MM:SS."""

        assert formatting.format_duration(0) == "00:00:00"
        assert formatting.format_duration(65) == "00:01:05"
        assert formatting.format_duration(3723.9) == "01:02:03"

    def test_format_duration__multi_day_seconds__includes_day_prefix(self) -> None:
        """Durations of 24 hours or more include a '<N>d ' prefix."""

        assert formatting.format_duration(86400 + 3661) == "1d 01:01:01"

    def test_format_duration__negative_seconds__clamps_to_zero(self) -> None:
        """Negative durations caused by clock skew clamp safely to 00:00:00."""

        assert formatting.format_duration(-12.5) == "00:00:00"


class TestFormatEndpoint:
    """Tests for format_endpoint."""

    def test_format_endpoint__ipv4_tuple__formats_host_colon_port(self) -> None:
        """IPv4 address tuples format as host:port."""

        assert formatting.format_endpoint(("192.168.1.10", 4444)) == "192.168.1.10:4444"

    def test_format_endpoint__ipv6_tuple__brackets_host(self) -> None:
        """IPv6 address tuples wrap the host address in brackets."""

        assert formatting.format_endpoint(("::1", 4444, 0, 0)) == "[::1]:4444"

    def test_format_endpoint__none_or_empty__returns_fallback(self) -> None:
        """None or empty values return the configured fallback string."""

        assert formatting.format_endpoint(None) == "unknown"
        assert formatting.format_endpoint("   ", fallback="n/a") == "n/a"

    def test_format_endpoint__plain_string__returns_trimmed_string(self) -> None:
        """Non-tuple string endpoints pass through cleanly."""

        assert formatting.format_endpoint("memory://server") == "memory://server"
