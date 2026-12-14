"""Core integration tests for Application orchestration, M x N composition, and transport wrapping."""

import pytest

from declusor import config, contract, testing

from .conftest import InMemoryAppFactory


class _PassthroughLayer(contract.ITransportLayer):
    """Minimal ITransportLayer decorator used to verify transport wrapping in integration tests."""

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        return self._transport.read(max_bytes)

    def write(self, data: bytes, /) -> None:
        self._transport.write(data)


class TestApplicationIntegration:
    """Multi-component integration tests wiring Application, Router, PromptLoop, implants, and transports."""

    def test_application_run__in_memory_lifecycle__renders_launcher_routes_commands_and_closes_listener(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Exercise complete Application lifecycle end-to-end using in-memory transports and doubles."""

        harness = make_in_memory_app(inputs=["command whoami", "exit"])
        session_config = testing.create_dummy_session_config(
            implant_kind=testing.DummyImplant.name,
            transport_kind=testing.DummyTransportExtension.name,
            host="127.0.0.1",
            port=9999,
        )

        harness.app.run(session_config)

        assert any("dummy" in msg or "127.0.0.1" in msg for msg in harness.view.messages)
        assert harness.listener.is_closed is True
        assert harness.listener.accepted_count == 1
        assert "command" in harness.router.routes
        assert "exit" in harness.router.routes
        assert harness.view.binary_data == [b"chunk1\n", b"chunk2\n"]

    def test_application_run__m_by_n_transport_wrapping__passes_wrapped_transport_and_connector(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Application renders client connector, wraps accepted transport, and forwards it to implant runtime."""

        implant_runtime = testing.DummyImplantRuntime()
        testing.DummyImplant.runtime_instance = implant_runtime

        transport_runtime = testing.DummyTransportRuntime(
            wrapper=_PassthroughLayer,
            connectors={config.TargetRuntime.PYTHON.value: "def _connect():\n    return 'wrapped'"},
        )
        testing.DummyTransportExtension.runtime_instance = transport_runtime

        try:
            harness = make_in_memory_app(inputs=["command id", "exit"])
            session_config = testing.create_dummy_session_config(
                implant_kind=testing.DummyImplant.name,
                transport_kind=testing.DummyTransportExtension.name,
                host="127.0.0.1",
                port=9999,
            )

            harness.app.run(session_config)

            assert harness.listener.is_closed is True
            assert harness.listener.accepted_count == 1
            assert len(implant_runtime.received_transports) == 1
            assert isinstance(implant_runtime.received_transports[0], _PassthroughLayer)
            assert testing.DummyImplant.received_client_connectors[-1] == "def _connect():\n    return 'wrapped'"
            assert harness.view.binary_data == [b"chunk1\n", b"chunk2\n"]
        finally:
            testing.DummyImplant.reset()
            testing.DummyTransportExtension.reset()

    def test_application_run__incompatible_target_runtime__raises_invalid_operation(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Application rejects composing an implant with a transport that lacks its target_runtime."""

        class _PosixOnlyTransport(testing.DummyTransportExtension):
            name = "posix_only_transport"
            supported_target_runtimes = frozenset({config.TargetRuntime.POSIX_SH.value})

        harness = make_in_memory_app(transport_ext=_PosixOnlyTransport)
        session_config = testing.create_dummy_session_config(
            implant_kind=testing.DummyImplant.name,
            transport_kind=_PosixOnlyTransport.name,
        )

        with pytest.raises(config.InvalidOperation, match="does not support implant"):
            harness.app.run(session_config)

    def test_application_run__disconnect_during_command__reports_error_and_closes_listener(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Application reports ConnectionClosed errors to the view and releases the listener."""

        disconnect_conn = testing.DummyConnection()
        disconnect_conn.write_error = config.ConnectionClosed("peer reset connection")
        testing.DummyImplant.runtime_instance = testing.DummyImplantRuntime(connection_to_return=disconnect_conn)

        try:
            harness = make_in_memory_app(inputs=["command whoami", "exit"])
            session_config = testing.create_dummy_session_config(
                implant_kind=testing.DummyImplant.name,
                transport_kind=testing.DummyTransportExtension.name,
                host="127.0.0.1",
                port=9999,
            )

            harness.app.run(session_config)

            assert len(harness.view.errors) == 1
            assert isinstance(harness.view.errors[0], config.ConnectionClosed)
            assert harness.listener.is_closed is True
            assert disconnect_conn.is_closed is True
        finally:
            testing.DummyImplant.reset()
