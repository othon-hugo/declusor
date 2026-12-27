"""Unit and loopback tests for TcpTransportExtension and its client connectors."""

import pytest
from declusor import config, testing

from declusor_transport_tcp import TcpTransportExtension


class TestTcpTransportExtension:
    """Verify plain TCP transport runtime, validation, and client connectors."""

    def test_render_client_connector__python_and_posix__produces_expected_connectors(self) -> None:
        """Render Python and POSIX connectors and reject unsupported runtimes."""

        cfg = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}))
        runtime = TcpTransportExtension.build_runtime(cfg)

        py_connector = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)
        assert "def _connect(sock=None):" in py_connector
        assert "127.0.0.1" in py_connector
        assert "4444" in py_connector
        assert "'" not in py_connector

        sh_connector = runtime.render_client_connector(config.TargetRuntime.POSIX_SH.value)
        assert sh_connector == 'exec 3<>"/dev/tcp/127.0.0.1/4444" || exit 1'

        with pytest.raises(config.TransportError):
            runtime.render_client_connector("unsupported_runtime")

    def test_validate__shell_injection_host__raises_parser_error(self) -> None:
        """Reject hosts containing shell or Python injection metacharacters."""

        cfg = TcpTransportExtension.build_config('127.0.0.1";id;#', 4444, TcpTransportExtension.extract_options({}))

        with pytest.raises(config.ParserError, match="forbidden characters"):
            TcpTransportExtension.validate(cfg)

    def test_python_connector__stageless_and_staged_roundtrip__succeeds(self) -> None:
        """Verify both _connect() and _connect(sock) interoperate with TcpTransportRuntime."""

        testing.assert_python_connector_roundtrip(TcpTransportExtension)

    def test_wrap_transport__timeout_propagation__applies_only_when_configured(self) -> None:
        """wrap_transport applies TransportConfig.timeout when set and preserves existing timeout when None."""

        cfg_with_timeout = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}), timeout=4.5)
        base_with = testing.DummyTransport()
        base_with.timeout = 1.0
        TcpTransportExtension.build_runtime(cfg_with_timeout).wrap_transport(base_with)
        assert base_with.timeout == 4.5

        cfg_without_timeout = TcpTransportExtension.build_config("127.0.0.1", 4444, TcpTransportExtension.extract_options({}), timeout=None)
        base_without = testing.DummyTransport()
        base_without.timeout = 2.0
        TcpTransportExtension.build_runtime(cfg_without_timeout).wrap_transport(base_without)
        assert base_without.timeout == 2.0
