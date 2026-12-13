"""Core integration tests for Application orchestration, routing, and transport wrapping."""

from declusor import config, testing, transport

from .conftest import InMemoryAppFactory


class TestApplicationIntegration:
    """Multi-component integration tests wiring Application, Router, PromptLoop, and transports."""

    def test_application_run__in_memory_lifecycle__renders_launcher_routes_commands_and_closes_listener(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Exercise complete Application lifecycle end-to-end using in-memory transports and doubles."""

        harness = make_in_memory_app(inputs=["command whoami", "exit"])
        plugin_config = testing.create_dummy_plugin_config(
            kind=testing.DummyPlugin.name,
            host="127.0.0.1",
            port=9999,
        )

        harness.app.run(plugin_config)

        assert any("dummy" in msg or "127.0.0.1" in msg for msg in harness.view.messages)
        assert harness.listener.is_closed is True
        assert harness.listener.accepted_count == 1
        assert "command" in harness.router.routes
        assert "exit" in harness.router.routes
        assert harness.view.binary_data == [b"chunk1\n", b"chunk2\n"]

    def test_application_run__xor_transport_layer_with_custom_key__wraps_transport_and_runs_session(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Application forwards custom transport_key into wrap_transport for XOR transport layers."""

        runtime = testing.DummyPluginRuntime()
        testing.DummyPlugin.runtime_instance = runtime

        harness = make_in_memory_app(inputs=["command id", "exit"])
        plugin_config = testing.create_dummy_plugin_config(
            kind=testing.DummyPlugin.name,
            host="127.0.0.1",
            port=9999,
            transport_layer=config.TransportLayer.XOR,
            transport_key=b"integration-secret-key",
        )

        harness.app.run(plugin_config)

        assert harness.listener.is_closed is True
        assert harness.listener.accepted_count == 1
        assert len(runtime.received_transports) == 1
        assert isinstance(runtime.received_transports[0], transport.XorTransport)
        assert harness.view.binary_data == [b"chunk1\n", b"chunk2\n"]

    def test_application_run__disconnect_during_command__reports_error_and_closes_listener(
        self,
        make_in_memory_app: InMemoryAppFactory,
    ) -> None:
        """Application reports ConnectionClosed errors to the view and releases the listener."""

        disconnect_conn = testing.DummyConnection()
        disconnect_conn.write_error = config.ConnectionClosed("peer reset connection")
        testing.DummyPlugin.runtime_instance = testing.DummyPluginRuntime(connection_to_return=disconnect_conn)

        harness = make_in_memory_app(inputs=["command whoami", "exit"])
        plugin_config = testing.create_dummy_plugin_config(
            kind=testing.DummyPlugin.name,
            host="127.0.0.1",
            port=9999,
        )

        harness.app.run(plugin_config)

        assert len(harness.view.errors) == 1
        assert isinstance(harness.view.errors[0], config.ConnectionClosed)
        assert harness.listener.is_closed is True
        assert disconnect_conn.is_closed is True
