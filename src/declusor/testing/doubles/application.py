"""Deterministic application test double recording execution calls."""

from __future__ import annotations

from declusor import contract, core
from declusor.testing.doubles.input_source import DummyInputSource
from declusor.testing.doubles.router import DummyRouter
from declusor.testing.doubles.runner import DummySessionRunner
from declusor.testing.doubles.transport import MemoryTransportListener
from declusor.testing.doubles.view import DummyView


class DummyApplication(core.Application):
    """Fully-typed test double for Application lifecycle in CLI and integration tests."""

    def __init__(
        self,
        implant_manager: core.ImplantManager | None = None,
        transport_manager: core.TransportManager | None = None,
        run_error: BaseException | None = None,
        *,
        router: contract.IRouter | None = None,
        view: contract.IView | None = None,
        session_runner: contract.ISessionRunner | None = None,
        input_source: contract.IInputSource | None = None,
        launcher_renderer: core.LauncherRenderer | None = None,
        transport_listener: contract.ITransportListener | None = None,
    ) -> None:
        """Initialize application double with injected components and error policy."""

        active_view = view if view is not None else DummyView()
        i_mgr = implant_manager if implant_manager is not None else core.ImplantManager()
        t_mgr = transport_manager if transport_manager is not None else core.TransportManager()

        super().__init__(
            router if router is not None else DummyRouter(),
            active_view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=launcher_renderer if launcher_renderer is not None else core.LauncherRenderer(active_view),
            session_runner=session_runner if session_runner is not None else DummySessionRunner(),
            input_source=input_source if input_source is not None else DummyInputSource(),
            transport_listener=transport_listener if transport_listener is not None else MemoryTransportListener(),
        )
        self.run_error: BaseException | None = run_error
        self.run_calls: list[contract.SessionConfig] = []

    def run(self, session_config: contract.SessionConfig, /) -> None:
        """Simulate running the application lifecycle."""

        self.run_calls.append(session_config)

        if self.run_error is not None:
            raise self.run_error
