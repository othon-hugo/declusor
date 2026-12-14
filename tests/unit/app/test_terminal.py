"""Unit tests for create_terminal_application factory and explicit DI wiring."""

from pathlib import Path

import pytest

from declusor import app, contract, core, testing


def _make_dependencies() -> tuple[
    core.Router,
    testing.DummyView,
    testing.DummyInputSource,
    testing.DummySessionRunner,
    core.ImplantManager,
    core.TransportManager,
    core.LauncherRenderer,
    testing.MemoryTransportListener,
]:
    router = core.Router()
    view = testing.DummyView()
    input_source = testing.DummyInputSource()
    session_runner = testing.DummySessionRunner()
    implant_manager = core.ImplantManager()
    transport_manager = core.TransportManager()
    renderer = core.LauncherRenderer(view)
    listener = testing.MemoryTransportListener()

    return router, view, input_source, session_runner, implant_manager, transport_manager, renderer, listener


class TestCreateTerminalApplicationInjectedDependencies:
    """Tests verifying create_terminal_application behavior with injected dependencies."""

    def test_create_terminal_application__all_injected_dependencies__returns_terminal_application(self) -> None:
        """create_terminal_application returns an Application wired with all injected dependencies."""

        router, view, input_source, runner, i_mgr, t_mgr, renderer, listener = _make_dependencies()
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        i_mgr.register(testing.DummyImplant)
        t_mgr.register(testing.DummyTransportExtension)

        declusor_app = app.create_terminal_application(
            router=router,
            view=view,
            input_source=input_source,
            session_runner=runner,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=renderer,
            transport_listener=listener,
        )

        assert isinstance(declusor_app, core.Application)
        assert declusor_app.router is router
        assert declusor_app.view is view
        assert declusor_app.input_source is input_source
        assert declusor_app.session_runner is runner
        assert declusor_app.implant_manager is i_mgr
        assert declusor_app.transport_manager is t_mgr
        assert declusor_app._launcher_renderer is renderer
        assert declusor_app._transport_listener is listener
        assert declusor_app.router.routes == ()

    def test_create_terminal_application__without_search_dirs__does_not_run_discovery(self) -> None:
        """create_terminal_application preserves injected managers without re-running discovery."""

        router, view, input_source, runner, i_mgr, t_mgr, renderer, listener = _make_dependencies()
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        i_mgr.register(testing.DummyImplant)
        t_mgr.register(testing.DummyTransportExtension)

        declusor_app = app.create_terminal_application(
            router=router,
            view=view,
            input_source=input_source,
            session_runner=runner,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=renderer,
            transport_listener=listener,
        )

        assert declusor_app.implant_manager.names() == (testing.DummyImplant.name,)
        assert declusor_app.transport_manager.names() == (testing.DummyTransportExtension.name,)
        assert "shell_socket" not in declusor_app.implant_manager.names()

    def test_create_terminal_application__with_search_dirs__runs_discovery(self, tmp_path: Path) -> None:
        """create_terminal_application invokes discovery when search_dirs are explicitly supplied."""

        router, view, input_source, runner, i_mgr, t_mgr, renderer, listener = _make_dependencies()

        declusor_app = app.create_terminal_application(
            implant_search_dirs=[tmp_path],
            transport_search_dirs=[tmp_path],
            router=router,
            view=view,
            input_source=input_source,
            session_runner=runner,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=renderer,
            transport_listener=listener,
        )

        assert isinstance(declusor_app, core.Application)
        assert "shell_socket" in declusor_app.implant_manager.names()
        assert "tcp" in declusor_app.transport_manager.names()

    def test_create_terminal_application__orchestration_in_memory_run__executes_cleanly_without_live_io(
        self,
        tmp_path: Path,
    ) -> None:
        """create_terminal_application enables full in-memory orchestration and execution."""

        dummy_conn = testing.DummyConnection()
        dummy_runtime = testing.DummyImplantRuntime(
            connection_to_return=dummy_conn,
            launcher_delivery=contract.LauncherDelivery(script=b"#!/bin/sh\necho agent_ready"),
        )
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = dummy_runtime

        router, view, input_source, runner, i_mgr, t_mgr, renderer, listener = _make_dependencies()
        i_mgr.register(testing.DummyImplant)
        t_mgr.register(testing.DummyTransportExtension)
        _ = listener.create_client()

        orchestrated_app = app.create_terminal_application(
            router=router,
            view=view,
            input_source=input_source,
            session_runner=runner,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=renderer,
            transport_listener=listener,
        )

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        session_config = testing.create_dummy_session_config(
            implant_kind=testing.DummyImplant.name,
            transport_kind=testing.DummyTransportExtension.name,
            host="127.0.0.1",
            port=9999,
            filesystem=fs,
        )

        orchestrated_app.run(session_config)

        assert dummy_conn.initialize_called
        assert "echo agent_ready" in "\n".join(view.messages)
        assert len(runner.run_calls) == 1


class TestCreateTerminalApplicationCallSignatures:
    """Tests verifying argument passing rules and call signatures of create_terminal_application."""

    def test_create_terminal_application_keyword_only__rejects_positional_router(self) -> None:
        """create_terminal_application rejects keyword-only dependencies passed positionally."""

        router, view, input_source, runner, i_mgr, t_mgr, renderer, listener = _make_dependencies()

        with pytest.raises(TypeError):
            app.create_terminal_application(
                None,
                None,
                router,  # type: ignore[misc]
                view=view,
                input_source=input_source,
                session_runner=runner,
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                launcher_renderer=renderer,
                transport_listener=listener,
            )

    def test_create_terminal_application_positional__search_dirs_accepts_sequence_of_paths(
        self,
        tmp_path: Path,
    ) -> None:
        """create_terminal_application accepts search_dirs as positional parameters."""

        router, view, input_source, runner, i_mgr, t_mgr, renderer, listener = _make_dependencies()

        declusor_app = app.create_terminal_application(
            [tmp_path],
            [tmp_path],
            router=router,
            view=view,
            input_source=input_source,
            session_runner=runner,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=renderer,
            transport_listener=listener,
        )

        assert isinstance(declusor_app, core.Application)
