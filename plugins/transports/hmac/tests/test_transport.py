"""Unit and loopback interop tests for HmacTransportExtension and its Python initiator connector."""

import pytest
from declusor import config, testing

from declusor_transport_hmac import HmacTransportExtension


class TestHmacTransportExtension:
    """Verify HMAC transport CLI options, responder wrapping, and initiator connector interop."""

    def test_validate__empty_transport_key__raises_parser_error(self) -> None:
        """Reject empty transport_key during validation."""

        options = HmacTransportExtension.extract_options({"transport_key": ""})
        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, options)

        with pytest.raises(config.ParserError, match="cannot be empty"):
            HmacTransportExtension.validate(cfg)

    def test_validate__shell_injection_host__raises_parser_error(self) -> None:
        """Reject hosts containing injection metacharacters."""

        cfg = HmacTransportExtension.build_config("127.0.0.1`id`", 4444, HmacTransportExtension.extract_options({}))

        with pytest.raises(config.ParserError, match="forbidden characters"):
            HmacTransportExtension.validate(cfg)

    def test_python_connector__single_quote_free_and_roundtrip__succeeds(self) -> None:
        """Verify generated Python initiator connector avoids single quotes and passes stageless + staged round-trips."""

        options = {"transport_key": "custom-hmac-secret"}
        cfg = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options(options))
        connector = HmacTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        assert "'" not in connector
        testing.assert_python_connector_roundtrip(HmacTransportExtension, options=options)

    def test_wrap_transport__timeout_propagation__applies_only_when_configured(self) -> None:
        """wrap_transport applies TransportConfig.timeout when set and preserves existing timeout when None."""

        cfg_with_timeout = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({}), timeout=4.5)
        base_with = testing.DummyTransport()
        base_with.timeout = 1.0
        HmacTransportExtension.build_runtime(cfg_with_timeout).wrap_transport(base_with)
        assert base_with.timeout == 4.5

        cfg_without_timeout = HmacTransportExtension.build_config("127.0.0.1", 4444, HmacTransportExtension.extract_options({}), timeout=None)
        base_without = testing.DummyTransport()
        base_without.timeout = 2.0
        HmacTransportExtension.build_runtime(cfg_without_timeout).wrap_transport(base_without)
        assert base_without.timeout == 2.0

    def test_configure_parser__transport_key_help__documents_fallback_default(self) -> None:
        """Help text for --transport-key documents the built-in fallback key default."""

        import argparse

        parser = argparse.ArgumentParser(prog="declusor")
        HmacTransportExtension.configure_parser(parser)
        help_text = parser.format_help()

        assert "default:" in help_text
        assert "built-in fallback key" in help_text
