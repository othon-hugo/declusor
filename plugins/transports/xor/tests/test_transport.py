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

    def test_wrap_transport__timeout_propagation__applies_only_when_configured(self) -> None:
        """wrap_transport applies TransportConfig.timeout when set and preserves existing timeout when None."""

        cfg_with_timeout = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({}), timeout=4.5)
        base_with = testing.DummyTransport()
        base_with.timeout = 1.0
        XorTransportExtension.build_runtime(cfg_with_timeout).wrap_transport(base_with)
        assert base_with.timeout == 4.5

        cfg_without_timeout = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({}), timeout=None)
        base_without = testing.DummyTransport()
        base_without.timeout = 2.0
        XorTransportExtension.build_runtime(cfg_without_timeout).wrap_transport(base_without)
        assert base_without.timeout == 2.0

    def test_python_connector__init_failure_closes_created_socket(self) -> None:
        """XOR Python connector closes the created socket if _XorChannel initialization raises."""

        from collections.abc import Callable
        from typing import cast

        cfg = XorTransportExtension.build_config("127.0.0.1", 4444, XorTransportExtension.extract_options({"transport_key": "secret"}))
        connector = XorTransportExtension.build_runtime(cfg).render_client_connector(config.TargetRuntime.PYTHON.value)

        dummy_sock = testing.DummySocket()
        namespace: dict[str, object] = {}
        exec(compile(connector, "<xor-connector>", "exec"), namespace)

        class _FakeSocketModule:
            @staticmethod
            def create_connection(_addr: tuple[str, int]) -> testing.DummySocket:
                return dummy_sock

        class _FailingXorChannel:
            def __init__(self, _sock: object, _key: bytes) -> None:
                raise ValueError("bad init")

        namespace["socket"] = _FakeSocketModule
        namespace["_XorChannel"] = _FailingXorChannel
        connect_fn = cast(Callable[[], object], namespace["_connect"])

        with pytest.raises(ValueError, match="bad init"):
            connect_fn()

        assert dummy_sock.closed is True

    def test_configure_parser__transport_key_help__documents_fallback_default(self) -> None:
        """Help text for --transport-key documents the built-in fallback key default."""

        import argparse

        parser = argparse.ArgumentParser(prog="declusor")
        XorTransportExtension.configure_parser(parser)
        help_text = parser.format_help()

        assert "default:" in help_text
        assert "built-in fallback key" in help_text
