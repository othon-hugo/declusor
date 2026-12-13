"""Shared fixtures and pytest marker hooks for core integration tests."""

from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import pytest

from declusor import contract, core, presentation, testing, transport


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Apply the 'integration' marker automatically to all tests under tests/integration/."""

    integration_dir = Path(__file__).parent.resolve()

    for item in items:
        if integration_dir in Path(item.fspath).resolve().parents:
            item.add_marker(pytest.mark.integration)


@dataclass(frozen=True)
class InMemoryAppHarness:
    """Bundled core collaborators for deterministic in-memory Application integration tests."""

    app: core.Application
    router: core.Router
    view: testing.DummyView
    input_source: testing.DummyInputSource
    plugin_manager: core.PluginManager
    listener: testing.MemoryTransportListener
    client_transport: testing.MemoryTransport


class InMemoryAppFactory(Protocol):
    """Callable protocol for building an in-memory Application integration harness."""

    def __call__(
        self,
        *,
        inputs: Sequence[str] = ("command whoami", "exit"),
        plugin: type[contract.IPluginExtension[contract.ParsedArguments]] | None = None,
        prompt_name: str = "declusor_integration",
    ) -> InMemoryAppHarness:
        """Create a wired in-memory Application harness."""

        ...


type DropinPluginWriter = Callable[[Path, str], Path]


@pytest.fixture
def make_in_memory_app() -> InMemoryAppFactory:
    """Build a fully-wired core.Application backed by in-memory transports and doubles."""

    def _factory(
        *,
        inputs: Sequence[str] = ("command whoami", "exit"),
        plugin: type[contract.IPluginExtension[contract.ParsedArguments]] | None = None,
        prompt_name: str = "declusor_integration",
    ) -> InMemoryAppHarness:
        router = core.Router()
        view = testing.DummyView()
        input_source = testing.DummyInputSource(inputs)
        prompt_loop = presentation.PromptLoop(prompt_name, router=router, session=None)

        plugin_manager = core.PluginManager()
        plugin_manager.register(plugin if plugin is not None else testing.DummyPlugin)

        client_tx, server_tx = testing.create_memory_transport_pair()
        listener = testing.MemoryTransportListener(incoming_transports=[server_tx])

        application = core.Application(
            router,
            view,
            plugin_manager=plugin_manager,
            launcher_renderer=core.LauncherRenderer(view),
            session_runner=prompt_loop,
            input_source=input_source,
            transport_listener=listener,
        )

        return InMemoryAppHarness(
            app=application,
            router=router,
            view=view,
            input_source=input_source,
            plugin_manager=plugin_manager,
            listener=listener,
            client_transport=client_tx,
        )

    return _factory


@pytest.fixture
def write_dropin_plugin(tests_data_dir: Path) -> DropinPluginWriter:
    """Copy the synthetic plugin fixture under ``base_dir / name`` with the requested plugin name."""

    template_file = tests_data_dir / "plugins" / "synthetic_plugin" / "plugin.py"
    template_source = template_file.read_text(encoding="utf-8")

    def _writer(base_dir: Path, name: str = "synthetic_plugin") -> Path:
        plugin_dir = base_dir / name
        plugin_dir.mkdir(parents=True, exist_ok=True)
        plugin_file = plugin_dir / "plugin.py"
        plugin_file.write_text(
            template_source.replace('name = "synthetic_plugin"', f"name = {name!r}", 1),
            encoding="utf-8",
        )
        return plugin_file

    return _writer


@pytest.fixture
def loopback_tcp_listener() -> Generator[transport.TcpListener, None, None]:
    """Provide an ephemeral loopback TcpListener and guarantee cleanup on teardown."""

    listener = transport.TcpListener("127.0.0.1", 0)
    try:
        yield listener
    finally:
        listener.close()
