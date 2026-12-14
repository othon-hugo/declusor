"""Core integration tests verifying dynamic transport discovery from directories and entry points."""

from dataclasses import dataclass
from pathlib import Path

from declusor import app, contract, core, testing

from .conftest import DropinTransportWriter


@dataclass(frozen=True)
class _FakeTransportEntryPoint:
    """Minimal IEntryPoint test double for transport entry-point discovery tests."""

    name: str
    transport_cls: contract.TransportExtensionType

    def load(self) -> contract.TransportExtensionType:
        return self.transport_cls


def _make_terminal_app(
    *,
    transport_search_dirs: list[Path] | None = None,
    transport_manager: core.TransportManager | None = None,
) -> core.Application:
    view = testing.DummyView()
    i_mgr = core.ImplantManager()
    t_mgr = transport_manager if transport_manager is not None else core.TransportManager()

    return app.create_terminal_application(
        None,
        transport_search_dirs,
        router=core.Router(),
        view=view,
        input_source=testing.DummyInputSource(),
        session_runner=testing.DummySessionRunner(),
        implant_manager=i_mgr,
        transport_manager=t_mgr,
        launcher_renderer=core.LauncherRenderer(view),
        transport_listener=testing.MemoryTransportListener(),
    )


class TestTransportDiscoveryIntegration:
    """Core integration tests for TransportManager discovery without concrete transport coupling."""

    def test_create_application__with_search_dirs__discovers_dropin_transport(
        self,
        tmp_path: Path,
        write_dropin_transport: DropinTransportWriter,
    ) -> None:
        """Application factory discovers drop-in transports from explicit transport_search_dirs."""

        write_dropin_transport(tmp_path, "extra_transport")

        declusor_app = _make_terminal_app(transport_search_dirs=[tmp_path])

        assert "extra_transport" in declusor_app.transport_manager.names()

    def test_transport_manager__combines_entry_points_and_directory_discovery(
        self,
        tmp_path: Path,
        write_dropin_transport: DropinTransportWriter,
    ) -> None:
        """TransportManager registers both entry-point transports and filesystem drop-in transports."""

        write_dropin_transport(tmp_path, "dir_transport")

        class EntryPointTransport(testing.DummyTransportExtension):
            name = "ep_transport"

        def fake_loader(*, group: str) -> list[contract.IEntryPoint[contract.TransportExtensionType]]:
            assert group == "declusor.transports"
            return [_FakeTransportEntryPoint(name="ep_transport", transport_cls=EntryPointTransport)]

        manager = core.TransportManager().discover(
            [tmp_path],
            entry_points_loader=fake_loader,
        )

        declusor_app = _make_terminal_app(transport_manager=manager)

        assert {"ep_transport", "dir_transport"}.issubset(declusor_app.transport_manager.names())
