"""Core integration tests verifying dynamic implant discovery from directories and entry points."""

from dataclasses import dataclass
from pathlib import Path

from declusor import app, contract, core, testing

from .conftest import DropinImplantWriter


@dataclass(frozen=True)
class _FakeImplantEntryPoint:
    """Minimal IEntryPoint test double for implant entry-point discovery tests."""

    name: str
    implant_cls: contract.ImplantExtensionType

    def load(self) -> contract.ImplantExtensionType:
        return self.implant_cls


def _make_terminal_app(
    *,
    implant_search_dirs: list[Path] | None = None,
    implant_manager: core.ImplantManager | None = None,
) -> core.Application:
    view = testing.DummyView()
    i_mgr = implant_manager if implant_manager is not None else core.ImplantManager()
    t_mgr = core.TransportManager()

    return app.create_terminal_application(
        implant_search_dirs,
        router=core.Router(),
        view=view,
        input_source=testing.DummyInputSource(),
        session_runner=testing.DummySessionRunner(),
        implant_manager=i_mgr,
        transport_manager=t_mgr,
        launcher_renderer=core.LauncherRenderer(view),
        transport_listener=testing.MemoryTransportListener(),
    )


class TestImplantDiscoveryIntegration:
    """Core integration tests for ImplantManager discovery without concrete implant coupling."""

    def test_create_application__with_search_dirs__discovers_dropin_implant(
        self,
        tmp_path: Path,
        write_dropin_implant: DropinImplantWriter,
    ) -> None:
        """Application factory discovers drop-in implants from explicit implant_search_dirs."""

        write_dropin_implant(tmp_path, "extra_client")

        declusor_app = _make_terminal_app(implant_search_dirs=[tmp_path])

        assert "extra_client" in declusor_app.implant_manager.names()

    def test_implant_manager__combines_entry_points_and_directory_discovery(
        self,
        tmp_path: Path,
        write_dropin_implant: DropinImplantWriter,
    ) -> None:
        """ImplantManager registers both entry-point implants and filesystem drop-in implants."""

        write_dropin_implant(tmp_path, "dir_implant")

        class EntryPointImplant(testing.DummyImplant):
            name = "ep_implant"

        def fake_loader(*, group: str) -> list[contract.IEntryPoint[contract.ImplantExtensionType]]:
            assert group == "declusor.implants"
            return [_FakeImplantEntryPoint(name="ep_implant", implant_cls=EntryPointImplant)]

        manager = core.ImplantManager().discover(
            [tmp_path],
            entry_points_loader=fake_loader,
        )

        declusor_app = _make_terminal_app(implant_manager=manager)

        assert {"ep_implant", "dir_implant"}.issubset(declusor_app.implant_manager.names())
