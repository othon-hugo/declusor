"""Unit tests verifying public exports of declusor.sdk."""

import declusor
from declusor import sdk


class TestSdkExports:
    """Verify the canonical public plugin SDK API."""

    def test_sdk_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public SDK symbol is exported and accessible."""

        expected = [
            "ALL_OPERATION_CODES",
            "AssetProcessor",
            "BaseOperationRenderer",
            "ConnectorTemplateStore",
            "OFFICIAL_ROUTES",
            "STATUS_ERR_PREFIX",
            "STATUS_OK_PREFIX",
            "format_status_error",
            "format_status_ok",
            "parse_status_envelope",
            "validate_implant_launchers",
        ]

        assert sorted(sdk.__all__) == sorted(expected)
        assert "sdk" in declusor.__all__

        for symbol in expected:
            assert symbol in dir(sdk), f"declusor.sdk is missing export: {symbol}"
            assert not symbol.startswith("_")
