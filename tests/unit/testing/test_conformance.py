"""Unit tests verifying ImplantConformanceTestSuite and TransportConformanceTestSuite behavior."""

import time
from collections.abc import Generator, Mapping
from pathlib import Path

import pytest

from declusor import config, contract, testing


class TestImplantConformanceHarness:
    """Verify behavior of the implant conformance validation harness."""

    def test_assert_conforms_to_implant_with_dummy_implant(self) -> None:
        """Ensure DummyImplant satisfies all conformance invariants."""

        testing.assert_conforms_to_implant(testing.DummyImplant)

    def test_assert_conforms_to_implant_with_tmp_path(self, tmp_path: Path) -> None:
        """Ensure conformance validation creates stagers and validates filesystem structure."""

        testing.assert_conforms_to_implant(testing.DummyImplant, tmp_path=tmp_path)

    def test_rejection_of_invalid_implant_class(self) -> None:
        """Ensure conformance verification raises AssertionError when passed an invalid implant class."""

        class InvalidImplant:
            pass

        with pytest.raises(AssertionError, match="must subclass contract.IImplantExtension"):
            testing.assert_conforms_to_implant(InvalidImplant)  # type: ignore[arg-type]

    def test_rejection_of_implant_ignoring_client_connector(self) -> None:
        """Ensure conformance rejects an implant whose runtime drops client_connector."""

        class _IgnoringConnectorImplant(testing.DummyImplant):
            name = "ignoring_connector_imp"
            supported_launcher_kinds = frozenset({config.LauncherKind.STAGELESS})

            @classmethod
            def build_runtime(
                cls,
                implant_config: contract.ImplantConfig[testing.DummyImplantConfig],
                /,
                *,
                client_connector: str = "",
            ) -> contract.IImplantRuntime:
                del client_connector
                return testing.DummyImplantRuntime(
                    client_script="echo static_no_connector",
                    launcher_kind=implant_config.launcher_kind,
                    timeout=implant_config.timeout,
                )

        with pytest.raises(AssertionError, match="DECLUSOR_CONFORMANCE_CONNECTOR"):
            testing.assert_conforms_to_implant(_IgnoringConnectorImplant)

    def test_rejection_of_implant_connection_read_not_raising_after_close(self) -> None:
        """Ensure conformance rejects connections whose read() silently ends after close()."""

        class _SilentReadAfterCloseConnection(testing.DummyConnection):
            def read(self) -> Generator[bytes, None, None]:
                if self.is_closed:
                    return
                yield from super().read()

        class _BadReadImplant(testing.DummyImplant):
            name = "bad_read_imp"

            @classmethod
            def build_runtime(
                cls,
                implant_config: contract.ImplantConfig[testing.DummyImplantConfig],
                /,
                *,
                client_connector: str = "",
            ) -> contract.IImplantRuntime:
                return _BadReadRuntime(implant_config.launcher_kind, client_connector, timeout=implant_config.timeout)

        class _BadReadRuntime(testing.DummyImplantRuntime):
            def __init__(self, kind: config.LauncherKind, connector: str, *, timeout: float | None = None) -> None:
                super().__init__(launcher_kind=kind, client_connector=connector, timeout=timeout)

            def create_connection(self, transport: contract.ITransport, /) -> contract.IConnection:
                return _SilentReadAfterCloseConnection(transport=transport, timeout=self._timeout)

        with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
            testing.assert_conforms_to_implant(_BadReadImplant)

    def test_rejection_of_implant_connection_not_propagating_timeout(self) -> None:
        """Ensure conformance rejects connections that do not propagate timeout to transport."""

        class _DroppedTimeoutConnection(testing.DummyConnection):
            @property
            def timeout(self) -> float | None:
                return self._timeout

            @timeout.setter
            def timeout(self, value: float | None, /) -> None:
                self._timeout = value

        class _BadTimeoutRuntime(testing.DummyImplantRuntime):
            def __init__(self, kind: config.LauncherKind, connector: str) -> None:
                super().__init__(launcher_kind=kind, client_connector=connector)

            def create_connection(self, transport: contract.ITransport, /) -> contract.IConnection:
                return _DroppedTimeoutConnection(transport=transport)

        class _BadTimeoutImplant(testing.DummyImplant):
            name = "bad_timeout_imp"

            @classmethod
            def build_runtime(
                cls,
                implant_config: contract.ImplantConfig[testing.DummyImplantConfig],
                /,
                *,
                client_connector: str = "",
            ) -> contract.IImplantRuntime:
                return _BadTimeoutRuntime(implant_config.launcher_kind, client_connector)

        with pytest.raises(AssertionError, match="timeout"):
            testing.assert_conforms_to_implant(_BadTimeoutImplant)

    def test_rejection_of_implant_parser_flag_collision(self) -> None:
        """Ensure conformance rejects an implant whose CLI flags collide with core parser flags."""

        class _CollidingImplant(testing.DummyImplant):
            name = "colliding_imp"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--timeout", dest="timeout", default=None)

        with pytest.raises((config.ParserError, AssertionError)):
            testing.assert_conforms_to_implant(_CollidingImplant)

    def test_rejection_of_implant_ignoring_config_timeout(self) -> None:
        """Ensure conformance rejects an implant whose build_runtime drops ImplantConfig.timeout."""

        class _IgnoringConfigTimeoutRuntime(testing.DummyImplantRuntime):
            def create_connection(self, transport: contract.ITransport, /) -> contract.IConnection:
                return testing.DummyConnection(transport=transport)

        class _IgnoringConfigTimeoutImplant(testing.DummyImplant):
            name = "ignoring_cfg_timeout_imp"

            @classmethod
            def build_runtime(
                cls,
                implant_config: contract.ImplantConfig[testing.DummyImplantConfig],
                /,
                *,
                client_connector: str = "",
            ) -> contract.IImplantRuntime:
                return _IgnoringConfigTimeoutRuntime(
                    launcher_kind=implant_config.launcher_kind,
                    client_connector=client_connector,
                )

        with pytest.raises(AssertionError, match="ImplantConfig.timeout"):
            testing.assert_conforms_to_implant(_IgnoringConfigTimeoutImplant)


class TestTransportConformanceHarness:
    """Verify behavior of the transport conformance validation harness."""

    def test_assert_conforms_to_transport_with_dummy_transport_extension(self) -> None:
        """Ensure DummyTransportExtension satisfies all transport conformance invariants."""

        testing.assert_conforms_to_transport(testing.DummyTransportExtension)

    def test_rejection_of_invalid_transport_class(self) -> None:
        """Ensure conformance verification raises AssertionError when passed an invalid transport class."""

        class InvalidTransport:
            pass

        with pytest.raises(AssertionError, match="must subclass contract.ITransportExtension"):
            testing.assert_conforms_to_transport(InvalidTransport)  # type: ignore[arg-type]

    def test_rejection_of_transport_missing_sock_param_when_upgrade_supported(self) -> None:
        """Ensure conformance rejects a Python connector lacking a sock parameter when upgrade is enabled."""

        class _NoSockArgTransport(testing.DummyTransportExtension):
            name = "no_sock_arg_tx"
            supports_socket_upgrade = True

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                return testing.DummyTransportRuntime(
                    transport_name=cls.name,
                    connectors={
                        config.TargetRuntime.PYTHON.value: "def _connect():\n    return ('10.0.0.2', 4567)\n",
                        config.TargetRuntime.BASH.value: 'exec 3<>"/dev/tcp/10.0.0.2/4567" || exit 1',
                    },
                )

        with pytest.raises(AssertionError, match="positional argument"):
            testing.assert_conforms_to_transport(_NoSockArgTransport)

    def test_rejection_of_transport_parser_flag_collision(self) -> None:
        """Ensure conformance rejects a transport whose CLI flags collide with core parser flags."""

        class _CollidingTransport(testing.DummyTransportExtension):
            name = "colliding_tx"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--connect-host", dest="connect_host", default=None)

        with pytest.raises((config.ParserError, AssertionError)):
            testing.assert_conforms_to_transport(_CollidingTransport)

    def test_assert_python_connector_roundtrip__client_startup_failure__fails_fast(self) -> None:
        """Early client thread errors surface immediately rather than blocking for 5s accept timeout."""

        class _CrashingClientTransport(testing.DummyTransportExtension):
            name = "crashing_client_tx"
            supports_socket_upgrade = False

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                class _LoopbackListener(testing.MemoryTransportListener):
                    def accept(self, timeout: float | None = None) -> contract.ITransport:
                        return super().accept(timeout=timeout)

                return testing.DummyTransportRuntime(
                    transport_name=cls.name,
                    listener_factory=lambda: _LoopbackListener(local_port=transport_config.port or 45678),
                    connectors={
                        config.TargetRuntime.PYTHON.value: "def _connect(sock=None):\n    raise RuntimeError('boom_startup')\n",
                        config.TargetRuntime.BASH.value: 'exec 3<>"/dev/tcp/127.0.0.1/45678" || exit 1',
                    },
                )

        start = time.monotonic()
        with pytest.raises(AssertionError, match="boom_startup"):
            testing.assert_python_connector_roundtrip(_CrashingClientTransport)
        elapsed = time.monotonic() - start
        assert elapsed < 2.0, f"Expected fail-fast client error, waited {elapsed:.2f}s"

    def test_assert_python_connector_roundtrip__real_socket_upgrade_and_idempotent_establish(self) -> None:
        """Verify roundtrip sends pre-upgrade probe bytes and calls establish() twice."""

        from declusor import transport as core_transport

        establish_counts: list[int] = []

        class _TrackingLayer(testing.DummyTransportLayer):
            def establish(self) -> None:
                super().establish()
                establish_counts.append(self.establish_calls)

        class _RealTcpLikeTransport(testing.DummyTransportExtension):
            name = "real_tcp_like_tx"
            supports_socket_upgrade = True

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                host = transport_config.effective_connect_host
                port = transport_config.port
                return testing.DummyTransportRuntime(
                    transport_name=cls.name,
                    listener_factory=lambda: core_transport.TcpListener(host, port),
                    wrapper=lambda inner: _TrackingLayer(inner),
                    host=host,
                    port=port,
                )

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> testing.DummyTransportConfig:
                return testing.DummyTransportConfig()

        testing.assert_python_connector_roundtrip(_RealTcpLikeTransport)
        assert establish_counts.count(2) >= 2

    def test_rejection_of_transport_ignoring_or_overwriting_config_timeout(self) -> None:
        """Ensure conformance rejects transports dropping explicit timeout or clobbering existing when None."""

        class _DropTimeoutTransport(testing.DummyTransportExtension):
            name = "drop_timeout_tx"

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                return testing.DummyTransportRuntime(
                    transport_name=cls.name,
                    host=transport_config.effective_connect_host,
                    port=transport_config.port,
                    timeout=None,
                )

        with pytest.raises(AssertionError, match="TransportConfig.timeout"):
            testing.assert_conforms_to_transport(_DropTimeoutTransport)

        class _OverwriteTimeoutRuntime(testing.DummyTransportRuntime):
            def wrap_transport(self, transport: contract.ITransport, /) -> contract.ITransport:
                if transport is None:
                    raise TypeError("transport cannot be None")
                transport.timeout = None
                return transport

        class _OverwriteTimeoutTransport(testing.DummyTransportExtension):
            name = "overwrite_timeout_tx"

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                return _OverwriteTimeoutRuntime(
                    transport_name=cls.name,
                    host=transport_config.effective_connect_host,
                    port=transport_config.port,
                    timeout=transport_config.timeout,
                )

        with pytest.raises(AssertionError, match="timeout"):
            testing.assert_conforms_to_transport(_OverwriteTimeoutTransport)

    def test_assert_bash_connector_roundtrip__real_socket_and_early_exit(self) -> None:
        """Verify Bash FD-3 roundtrip passes in both modes and fails fast when Bash exits nonzero."""

        from declusor import transport as core_transport

        class _RealBashTcpTransport(testing.DummyTransportExtension):
            name = "real_bash_tcp_tx"
            supports_socket_upgrade = True

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                host = transport_config.effective_connect_host
                port = transport_config.port
                return testing.DummyTransportRuntime(
                    transport_name=cls.name,
                    listener_factory=lambda: core_transport.TcpListener(host, port),
                    host=host,
                    port=port,
                    timeout=transport_config.timeout,
                )

        testing.assert_bash_connector_roundtrip(_RealBashTcpTransport)

        class _ExitingBashTransport(testing.DummyTransportExtension):
            name = "exiting_bash_tx"
            supports_socket_upgrade = False

            @classmethod
            def build_runtime(
                cls,
                transport_config: contract.TransportConfig[testing.DummyTransportConfig],
                /,
            ) -> contract.ITransportRuntime:
                return testing.DummyTransportRuntime(
                    transport_name=cls.name,
                    listener_factory=lambda: core_transport.TcpListener(transport_config.host, transport_config.port),
                    connectors={config.TargetRuntime.BASH.value: "exit 7"},
                )

        start = time.monotonic()
        with pytest.raises(AssertionError, match="exited"):
            testing.assert_bash_connector_roundtrip(_ExitingBashTransport)
        assert (time.monotonic() - start) < 2.0


class TestDummyImplantConformanceSuite(testing.ImplantConformanceTestSuite[testing.DummyImplantConfig]):
    """Verify standard implant conformance test suite inheritance using DummyImplant."""

    @pytest.fixture
    def implant_class(self) -> type[contract.IImplantExtension[testing.DummyImplantConfig]]:
        """Provide DummyImplant class for conformance suite execution."""

        return testing.DummyImplant


class TestDummyTransportConformanceSuite(testing.TransportConformanceTestSuite[testing.DummyTransportConfig]):
    """Verify standard transport conformance test suite inheritance using DummyTransportExtension."""

    supports_loopback_roundtrip = False

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[testing.DummyTransportConfig]]:
        """Provide DummyTransportExtension class for conformance suite execution."""

        return testing.DummyTransportExtension
