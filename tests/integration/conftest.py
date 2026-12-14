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
    implant_manager: core.ImplantManager
    transport_manager: core.TransportManager
    listener: testing.MemoryTransportListener
    client_transport: testing.MemoryTransport


class InMemoryAppFactory(Protocol):
    """Callable protocol for building an in-memory Application integration harness."""

    def __call__(
        self,
        *,
        inputs: Sequence[str] = ("command whoami", "exit"),
        implant: type[contract.IImplantExtension[contract.ParsedArguments]] | None = None,
        transport_ext: type[contract.ITransportExtension[contract.ParsedArguments]] | None = None,
        prompt_name: str = "declusor_integration",
    ) -> InMemoryAppHarness:
        """Create a wired in-memory Application harness."""

        ...


type DropinImplantWriter = Callable[[Path, str], Path]
type DropinTransportWriter = Callable[[Path, str], Path]


@pytest.fixture
def make_in_memory_app() -> InMemoryAppFactory:
    """Build a fully-wired core.Application backed by in-memory transports and doubles."""

    def _factory(
        *,
        inputs: Sequence[str] = ("command whoami", "exit"),
        implant: type[contract.IImplantExtension[contract.ParsedArguments]] | None = None,
        transport_ext: type[contract.ITransportExtension[contract.ParsedArguments]] | None = None,
        prompt_name: str = "declusor_integration",
    ) -> InMemoryAppHarness:
        router = core.Router()
        view = testing.DummyView()
        input_source = testing.DummyInputSource(inputs)
        prompt_loop = presentation.PromptLoop(prompt_name, router=router, session=None)

        implant_manager = core.ImplantManager()
        implant_manager.register(implant if implant is not None else testing.DummyImplant)

        transport_manager = core.TransportManager()
        transport_manager.register(transport_ext if transport_ext is not None else testing.DummyTransportExtension)

        client_tx, server_tx = testing.create_memory_transport_pair()
        listener = testing.MemoryTransportListener(incoming_transports=[server_tx])

        application = core.Application(
            router,
            view,
            implant_manager=implant_manager,
            transport_manager=transport_manager,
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
            implant_manager=implant_manager,
            transport_manager=transport_manager,
            listener=listener,
            client_transport=client_tx,
        )

    return _factory


@pytest.fixture
def write_dropin_implant(tests_data_dir: Path) -> DropinImplantWriter:
    """Copy the synthetic implant fixture under ``base_dir / name`` with the requested name."""

    template_file = tests_data_dir / "implants" / "synthetic_implant" / "implant.py"
    template_source = template_file.read_text(encoding="utf-8")

    def _writer(base_dir: Path, name: str = "synthetic_implant") -> Path:
        implant_dir = base_dir / name
        implant_dir.mkdir(parents=True, exist_ok=True)
        implant_file = implant_dir / "implant.py"
        implant_file.write_text(
            template_source.replace('name = "synthetic_implant"', f"name = {name!r}", 1),
            encoding="utf-8",
        )
        return implant_file

    return _writer


@pytest.fixture
def write_dropin_transport(tests_data_dir: Path) -> DropinTransportWriter:
    """Copy the synthetic transport fixture under ``base_dir / name`` with the requested name."""

    template_file = tests_data_dir / "transports" / "synthetic_transport" / "transport.py"
    template_source = template_file.read_text(encoding="utf-8")

    def _writer(base_dir: Path, name: str = "synthetic_transport") -> Path:
        transport_dir = base_dir / name
        transport_dir.mkdir(parents=True, exist_ok=True)
        transport_file = transport_dir / "transport.py"
        transport_file.write_text(
            template_source.replace('name = "synthetic_transport"', f"name = {name!r}", 1),
            encoding="utf-8",
        )
        return transport_file

    return _writer


@pytest.fixture
def loopback_tcp_listener() -> Generator[transport.TcpListener, None, None]:
    """Provide an ephemeral loopback TcpListener and guarantee cleanup on teardown."""

    listener = transport.TcpListener("127.0.0.1", 0)
    try:
        yield listener
    finally:
        listener.close()
