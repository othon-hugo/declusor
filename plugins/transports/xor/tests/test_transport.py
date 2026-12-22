"""Unit and loopback interop tests for XorTransportExtension and its Python connector."""

import pytest
from declusor import config, testing

from declusor_transport_xor import XorTransportExtension


class TestXorTransportExtension:
    """Verify XOR transport CLI options, runtime wrapping, and client connector interop."""

    def test_validate__empty_transport_key__raises_parser_error(self) -> None:
        """Reject empty transport_key during validation."""

        options = XorTransportExtension.extract_options({"transport_key": ""})
        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, options)

        with pytest.raises(config.ParserError, match="cannot be empty"):
            XorTransportExtension.validate(cfg)

    def test_validate__shell_injection_host__raises_parser_error(self) -> None:
        """Reject hosts containing injection metacharacters."""

        cfg = XorTransportExtension.build_config("127.0.0.1$(id)", 4444, XorTransportExtension.extract_options({}))

        with pytest.raises(config.ParserError, match="forbidden characters"):
            XorTransportExtension.validate(cfg)

    def test_python_connector__single_quote_free_and_roundtrip__succeeds(self) -> None:
        """Verify generated Python connector avoids single quotes and passes stageless + staged round-trips."""

        options = {"transport_key": "custom-xor-secret"}
        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options(options))
        connector = XorTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector
        testing.assert_python_connector_roundtrip(XorTransportExtension, options=options)
