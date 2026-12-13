"""Core integration tests verifying dynamic plugin discovery from directories and entry points."""

from dataclasses import dataclass
from pathlib import Path

from declusor import app, contract, core, testing

from .conftest import DropinPluginWriter


@dataclass(frozen=True)
class _FakeEntryPoint:
    """Minimal IEntryPoint test double for entry-point discovery integration tests."""

    name: str
    plugin_cls: contract.PluginExtensionType

    def load(self) -> contract.PluginExtensionType:
        return self.plugin_cls


def _make_terminal_app(
    *,
    search_dirs: list[Path] | None = None,
    plugin_manager: core.PluginManager | None = None,
) -> core.Application:
    view = testing.DummyView()
    manager = plugin_manager if plugin_manager is not None else core.PluginManager()

    return app.create_terminal_application(
        search_dirs,
        router=core.Router(),
        view=view,
        input_source=testing.DummyInputSource(),
        session_runner=testing.DummySessionRunner(),
        plugin_manager=manager,
        launcher_renderer=core.LauncherRenderer(view),
        transport_listener=testing.MemoryTransportListener(),
    )


class TestPluginDiscoveryIntegration:
    """Core integration tests for PluginManager discovery without concrete plugin coupling."""

    def test_create_application__with_search_dirs__discovers_dropin_plugin(
        self,
        tmp_path: Path,
        write_dropin_plugin: DropinPluginWriter,
    ) -> None:
        """Application factory discovers drop-in plugins from explicit search_dirs."""

        write_dropin_plugin(tmp_path, "extra_client")

        declusor_app = _make_terminal_app(search_dirs=[tmp_path])

        assert "extra_client" in declusor_app.plugin_manager.names()

    def test_plugin_manager__combines_entry_points_and_directory_discovery(
        self,
        tmp_path: Path,
        write_dropin_plugin: DropinPluginWriter,
    ) -> None:
        """PluginManager registers both entry-point plugins and filesystem drop-in plugins."""

        write_dropin_plugin(tmp_path, "dir_plugin")

        class EntryPointPlugin(testing.DummyPlugin):
            name = "ep_plugin"

        def fake_loader(*, group: str) -> list[contract.IEntryPoint]:
            assert group == "declusor.plugins"
            return [_FakeEntryPoint(name="ep_plugin", plugin_cls=EntryPointPlugin)]

        manager = core.PluginManager().discover(
            [tmp_path],
            entry_points_loader=fake_loader,
        )

        declusor_app = _make_terminal_app(plugin_manager=manager)

        assert {"ep_plugin", "dir_plugin"}.issubset(declusor_app.plugin_manager.names())
