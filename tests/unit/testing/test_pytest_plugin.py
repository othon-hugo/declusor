"""Unit tests verifying Pytest fixtures provided by declusor_testing."""

import importlib.metadata
import os
import subprocess
import sys

from declusor import contract, testing


class TestPytestPluginFixtures:
    """Verify standard fixtures provided by declusor.testing.pytest_plugin."""

    def test_view_and_input_fixtures(
        self,
        dummy_view: testing.DummyView,
        dummy_input_source: testing.DummyInputSource,
    ) -> None:
        """Ensure view and input fixtures inject correct in-memory doubles."""

        assert isinstance(dummy_view, testing.DummyView)
        assert isinstance(dummy_input_source, testing.DummyInputSource)

    def test_connection_and_renderer_fixtures(
        self,
        dummy_connection: testing.DummyConnection,
        dummy_renderer: testing.DummyOperationRenderer,
    ) -> None:
        """Ensure connection and renderer fixtures inject initialized doubles."""

        assert isinstance(dummy_connection, testing.DummyConnection)
        assert isinstance(dummy_renderer, testing.DummyOperationRenderer)

    def test_filestore_and_session_fixtures(
        self,
        dummy_file_store: testing.DummyImplantFileStore,
        test_session: contract.SessionContext,
    ) -> None:
        """Ensure filestore and session fixtures inject configured doubles."""

        assert isinstance(dummy_file_store, testing.DummyImplantFileStore)
        assert isinstance(test_session, contract.SessionContext)

    def test_runtime_and_implant_fixtures(
        self,
        dummy_runtime: testing.DummyImplantRuntime,
        dummy_implant: type[testing.DummyImplant],
        dummy_transport_extension: type[testing.DummyTransportExtension],
    ) -> None:
        """Ensure runtime, implant, and transport class fixtures inject clean doubles."""

        assert isinstance(dummy_runtime, testing.DummyImplantRuntime)
        assert issubclass(dummy_implant, contract.IImplantExtension)
        assert issubclass(dummy_transport_extension, contract.ITransportExtension)

    def test_router_and_application_fixtures(
        self,
        dummy_router: testing.DummyRouter,
        dummy_app: testing.DummyApplication,
    ) -> None:
        """Ensure router and application fixtures inject correct doubles."""

        assert isinstance(dummy_router, testing.DummyRouter)
        assert isinstance(dummy_app, testing.DummyApplication)

    def test_transport_fixtures(
        self,
        dummy_transport: testing.DummyTransport,
        dummy_socket: testing.DummySocket,
        memory_transport_pair: tuple[testing.MemoryTransport, testing.MemoryTransport],
        memory_transport_listener: testing.MemoryTransportListener,
    ) -> None:
        """Ensure transport, socket, and memory transport fixtures inject functional doubles."""

        assert isinstance(dummy_transport, testing.DummyTransport)
        assert isinstance(dummy_socket, testing.DummySocket)

        client_tx, server_tx = memory_transport_pair
        assert isinstance(client_tx, testing.MemoryTransport)
        assert isinstance(server_tx, testing.MemoryTransport)
        assert isinstance(memory_transport_listener, testing.MemoryTransportListener)

    def test_readline_fixture(
        self,
        dummy_readline: testing.DummyReadlineAdapter,
    ) -> None:
        """Ensure readline fixture injects configured dummy adapter double."""

        assert isinstance(dummy_readline, testing.DummyReadlineAdapter)
        assert dummy_readline.is_available is True

    def test_direct_pytest_invocation__without_disable_autoload_env__collects_cleanly(self) -> None:
        """Running pytest directly without PYTEST_DISABLE_PLUGIN_AUTOLOAD must not crash on duplicate registration."""

        env = {key: value for key, value in os.environ.items() if key != "PYTEST_DISABLE_PLUGIN_AUTOLOAD"}
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests/unit/testing/test_init.py"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15.0,
            check=False,
        )

        assert result.returncode == 0, f"stderr: {result.stderr}\nstdout: {result.stdout}"
        assert "Plugin already registered" not in result.stderr

    def test_pytest11_entry_point__is_not_registered_globally(self) -> None:
        """Production package metadata must not expose a global pytest11 entry point."""

        entry_point_names = [ep.name for ep in importlib.metadata.entry_points(group="pytest11")]

        assert "declusor_testing" not in entry_point_names
