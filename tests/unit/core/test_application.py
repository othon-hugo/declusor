"""Unit tests for Application orchestration and M x N connection lifecycle in declusor.core.application."""

import dataclasses
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from declusor import config, contract, controller, core, sdk, testing


class CompleterInputSource(testing.DummyInputSource):
    """Test double input source supporting setup_completer hook."""

    def __init__(self, inputs: Sequence[str] | None = None) -> None:
        """Initialize the completer-tracking input source."""

        super().__init__(inputs)
        self.completer_routes: Sequence[str] = ()
        self.assets_dir: Path | None = None
        self.modules_dir: Path | None = None
        self.route_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None = None

    def setup_completer(
        self,
        routes: Sequence[str],
        assets_dir: Path | None = None,
        route_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None = None,
        modules_dir: Path | None = None,
        /,
    ) -> None:
        """Record completer routes, asset directories, and positional completion modes."""

        self.completer_routes = routes
        self.assets_dir = assets_dir
        self.modules_dir = modules_dir
        self.route_completions = route_completions


def _make_managers(
    *implants: contract.ImplantExtensionType,
    transports: Sequence[contract.TransportExtensionType] = (),
) -> tuple[core.ImplantManager, core.TransportManager]:
    i_mgr = core.ImplantManager()
    for imp in implants:
        i_mgr.register(imp)

    t_mgr = core.TransportManager()
    for tx in transports or (testing.DummyTransportExtension,):
        t_mgr.register(tx)

    return i_mgr, t_mgr


class TestApplicationInitialization:
    """Tests verifying Application dependency injection and route initialization."""

    def test_application__init__defers_route_registration_until_implant_selection(self) -> None:
        """Application leaves implant-specific routes unregistered until run selects an implant."""

        router = core.Router()
        view = testing.DummyView()
        i_mgr, t_mgr = _make_managers()

        app = core.Application(
            router,
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            input_source=testing.DummyInputSource(),
            launcher_renderer=core.LauncherRenderer(view),
            transport_listener=testing.MemoryTransportListener(),
        )

        assert app.router.routes == ()

    def test_application_connect_routes__implant_map__extends_and_overrides_official_routes(self) -> None:
        """Implant registrations add custom routes and override official registrations, except protected routes."""

        router = core.Router()
        view = testing.DummyView()
        i_mgr, t_mgr = _make_managers()

        app = core.Application(
            router,
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            launcher_renderer=core.LauncherRenderer(view),
            input_source=testing.DummyInputSource(),
            transport_listener=testing.MemoryTransportListener(),
        )

        custom_controller = controller.call_exit
        implant_routes = {
            "eval": contract.RouteRegistration(custom_controller, contract.RouteHelp("Custom eval.")),
            "custom": contract.RouteRegistration(custom_controller, contract.RouteHelp("Custom route.")),
        }
        app._connect_routes(implant_routes)

        assert set(router.routes) == {"help", "exit", "clear", "eval", "custom"}
        assert router.locate("eval") is custom_controller
        assert router.help("eval") == contract.RouteHelp("Custom eval.")
        assert router.locate("custom") is custom_controller
        assert router.locate("exit") is controller.call_exit
        assert router.locate("clear") is controller.call_clear
        assert callable(router.locate("help"))

    def test_application__init_positional_only__rejects_keyword_arguments(self) -> None:
        """Application.__init__ enforces positional-only router and view parameters."""

        i_mgr, t_mgr = _make_managers()

        with pytest.raises(TypeError, match="positional-only"):
            core.Application(
                router=core.Router(),  # type: ignore[call-arg]
                view=testing.DummyView(),
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                session_runner=testing.DummySessionRunner(),
            )

    def test_application_connect_routes__existing_route_collision__does_not_partially_register(self) -> None:
        """A route collision is detected before any additional route is registered."""

        router = core.Router()
        router.connect("help", contract.RouteRegistration(controller.call_exit))
        view = testing.DummyView()
        i_mgr, t_mgr = _make_managers()

        app = core.Application(
            router,
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=core.LauncherRenderer(view),
            session_runner=testing.DummySessionRunner(),
            input_source=testing.DummyInputSource(),
            transport_listener=testing.MemoryTransportListener(),
        )

        with pytest.raises(config.DuplicateRouteError) as exc_info:
            app._connect_routes(testing.DummyImplant.routes)

        assert exc_info.value.route == "help"
        assert router.routes == ("help",)

    def test_application__properties__exposes_injected_collaborators(self) -> None:
        """Application exposes injected collaborators via properties."""

        router = core.Router()
        view = testing.DummyView()
        i_mgr, t_mgr = _make_managers()
        runner = testing.DummySessionRunner()
        input_source = testing.DummyInputSource()
        renderer = core.LauncherRenderer(view)
        listener = testing.MemoryTransportListener()

        app = core.Application(
            router,
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=renderer,
            session_runner=runner,
            input_source=input_source,
            transport_listener=listener,
        )

        assert app.router is router
        assert app.view is view
        assert app.implant_manager is i_mgr
        assert app.transport_manager is t_mgr
        assert app.session_runner is runner
        assert app.input_source is input_source
        assert app._launcher_renderer is renderer
        assert app._transport_listener is listener

    def test_application__init_with_none_dependency__raises_type_error(self) -> None:
        """Application.__init__ fails fast when any required dependency is None."""

        router = core.Router()
        view = testing.DummyView()
        i_mgr, t_mgr = _make_managers()
        runner = testing.DummySessionRunner()
        input_source = testing.DummyInputSource()
        renderer = core.LauncherRenderer(view)

        with pytest.raises(TypeError, match="input_source"):
            core.Application(
                router,
                view,
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                launcher_renderer=renderer,
                session_runner=runner,
                input_source=None,  # type: ignore[arg-type]
            )

        with pytest.raises(TypeError, match="transport_manager"):
            core.Application(
                router,
                view,
                implant_manager=i_mgr,
                transport_manager=None,  # type: ignore[arg-type]
                launcher_renderer=renderer,
                session_runner=runner,
                input_source=input_source,
            )


class TestApplicationLifecycle:
    """Tests verifying Application.run lifecycle coordination."""

    def test_application_run__implant_route_map__adds_custom_route_and_rejects_reconfiguration(self, tmp_path: Path) -> None:
        """Application routes include implant registrations and reject switching to another implant."""

        class EvalOnlyImplant(testing.DummyImplant):
            name = "eval_only"
            routes = {"extra": sdk.OFFICIAL_ROUTES["eval"]}

        class CommandOnlyImplant(testing.DummyImplant):
            name = "command_only"
            routes = {"other": sdk.OFFICIAL_ROUTES["command"]}

        dummy_conn = testing.DummyConnection()
        EvalOnlyImplant.reset()
        EvalOnlyImplant.runtime_instance = testing.DummyImplantRuntime(connection_to_return=dummy_conn)
        testing.DummyTransportExtension.reset()

        i_mgr, t_mgr = _make_managers(EvalOnlyImplant, CommandOnlyImplant)
        router = core.Router()
        input_source = CompleterInputSource()
        listener = testing.MemoryTransportListener()
        _ = listener.create_client()
        view = testing.DummyView()

        app = core.Application(
            router,
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            input_source=input_source,
            transport_listener=listener,
            launcher_renderer=core.LauncherRenderer(view),
        )
        session_cfg = testing.create_dummy_session_config(
            implant_kind=EvalOnlyImplant.name,
            transport_kind=testing.DummyTransportExtension.name,
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
        )

        app.run(session_cfg)

        assert "extra" in router.routes
        assert input_source.completer_routes == router.routes
        assert router.locate("extra") is controller.call_eval

        other_cfg = testing.create_dummy_session_config(
            implant_kind=CommandOnlyImplant.name,
            transport_kind=testing.DummyTransportExtension.name,
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
        )
        with pytest.raises(config.InvalidOperation, match="already configured"):
            app.run(other_cfg)

    def test_application_run__standard_lifecycle__renders_launcher_completes_handshake_and_runs_session(self, tmp_path: Path) -> None:
        """Application.run orchestrates launcher delivery, listener accept, handshake, and runner."""

        dummy_conn = testing.DummyConnection()
        dummy_runtime = testing.DummyImplantRuntime(
            client_script="launcher_script_payload",
            connection_to_return=dummy_conn,
        )
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = dummy_runtime

        i_mgr, t_mgr = _make_managers(testing.DummyImplant)
        router = core.Router()
        view = testing.DummyView()
        input_source = CompleterInputSource()
        runner = testing.DummySessionRunner()
        listener = testing.MemoryTransportListener()
        _ = listener.create_client()

        app = core.Application(
            router,
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=runner,
            input_source=input_source,
            transport_listener=listener,
            launcher_renderer=core.LauncherRenderer(view),
        )

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        session_cfg = testing.create_dummy_session_config(filesystem=fs)

        app.run(session_cfg)

        assert dummy_conn.initialize_called
        assert "launcher_script_payload" in view.messages
        assert input_source.assets_dir == fs.assets
        assert len(runner.run_calls) == 1

        active_session, active_router = runner.run_calls[0]
        assert active_router is router
        assert active_session.connection is dummy_conn
        assert active_session.view is view
        assert active_session.input is input_source
        assert active_session.implant is dummy_runtime.processor
        assert active_session.implant_name == session_cfg.implant.kind
        assert active_session.transport_name == session_cfg.transport.kind
        assert any("Listening on " in msg for msg in view.info_messages)
        assert any("Session established with " in msg for msg in view.success_messages)
        assert dummy_conn.is_closed is True
        assert listener.is_closed is True

    def test_application_run__delivery_modes_and_wrappers__respects_config_overrides(self, tmp_path: Path) -> None:
        """Application applies FILE/SILENT output modes and wrapper overrides cleanly."""

        dummy_conn = testing.DummyConnection()
        dummy_runtime = testing.DummyImplantRuntime(
            client_script="file_launcher_payload",
            connection_to_return=dummy_conn,
        )
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = dummy_runtime

        i_mgr, t_mgr = _make_managers(testing.DummyImplant)
        view = testing.DummyView()
        listener = testing.MemoryTransportListener()
        _ = listener.create_client()

        app = core.Application(
            core.Router(),
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            transport_listener=listener,
            launcher_renderer=core.LauncherRenderer(view),
            input_source=testing.DummyInputSource(),
        )

        output_file = tmp_path / "out" / "launcher.sh"
        session_cfg = testing.create_dummy_session_config(
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
            launcher_output_mode=config.LauncherOutputMode.FILE,
            launcher_output_path=output_file,
        )

        app.run(session_cfg)

        assert output_file.is_file()
        assert output_file.read_text(encoding="utf-8") == "file_launcher_payload"
        assert len(view.messages) == 0
        assert any(f"Launcher written to {output_file}." in msg for msg in view.info_messages)
        assert any("Session with " in msg and " closed." in msg for msg in view.info_messages)

    def test_application_run__clipboard_and_silent_modes__emits_info_only_when_not_silent(self, tmp_path: Path) -> None:
        """CLIPBOARD mode notifies operator via info channel; SILENT mode suppresses all lifecycle notices."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        i_mgr, t_mgr = _make_managers(testing.DummyImplant)

        clip_conn = testing.DummyConnection()
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = testing.DummyImplantRuntime(
            client_script="clip_payload",
            connection_to_return=clip_conn,
        )
        clip_view = testing.DummyView()
        clip_listener = testing.MemoryTransportListener()
        _ = clip_listener.create_client()
        clip_app = core.Application(
            core.Router(),
            clip_view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            transport_listener=clip_listener,
            launcher_renderer=core.LauncherRenderer(clip_view, clipboard_copier=lambda text, *, view=None: None),
            input_source=testing.DummyInputSource(),
        )
        clip_app.run(
            testing.create_dummy_session_config(
                filesystem=fs,
                launcher_output_mode=config.LauncherOutputMode.CLIPBOARD,
            )
        )
        assert clip_view.messages == []
        assert any("Launcher copied to system clipboard." in msg for msg in clip_view.info_messages)
        assert any("Session with " in msg and " closed." in msg for msg in clip_view.info_messages)

        silent_conn = testing.DummyConnection()
        testing.DummyImplant.runtime_instance = testing.DummyImplantRuntime(
            client_script="silent_payload",
            connection_to_return=silent_conn,
        )
        silent_view = testing.DummyView()
        silent_listener = testing.MemoryTransportListener()
        _ = silent_listener.create_client()
        silent_app = core.Application(
            core.Router(),
            silent_view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            transport_listener=silent_listener,
            launcher_renderer=core.LauncherRenderer(silent_view),
            input_source=testing.DummyInputSource(),
        )
        silent_app.run(
            testing.create_dummy_session_config(
                filesystem=fs,
                launcher_output_mode=config.LauncherOutputMode.SILENT,
            )
        )
        assert silent_view.messages == []
        assert silent_view.info_messages == []
        assert silent_view.success_messages == []

    def test_application_run__unknown_implant_or_transport__raises_not_found_error(self, tmp_path: Path) -> None:
        """Application.run raises ImplantNotFoundError or TransportNotFoundError before opening listener."""

        listener = testing.MemoryTransportListener()
        i_mgr, t_mgr = _make_managers()
        view = testing.DummyView()
        app = core.Application(
            core.Router(),
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            launcher_renderer=core.LauncherRenderer(view),
            session_runner=testing.DummySessionRunner(),
            input_source=testing.DummyInputSource(),
            transport_listener=listener,
        )

        session_cfg = testing.create_dummy_session_config(
            implant_kind="unregistered_implant",
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
        )

        with pytest.raises(config.ImplantNotFoundError) as exc_info:
            app.run(session_cfg)

        assert exc_info.value.implant_name == "unregistered_implant"
        assert listener.accepted_count == 0

    def test_application_run__errors_in_accept_handshake_or_runner__guarantee_cleanup(self, tmp_path: Path) -> None:
        """Errors during handshake or session execution propagate and close connection and listener."""

        listener = testing.MemoryTransportListener()
        _ = listener.create_client()

        dummy_conn = testing.DummyConnection()
        dummy_conn.initialize_error = config.ConnectionError("Protocol handshake timed out.")
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = testing.DummyImplantRuntime(connection_to_return=dummy_conn)

        i_mgr, t_mgr = _make_managers(testing.DummyImplant)
        view = testing.DummyView()

        app = core.Application(
            core.Router(),
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            transport_listener=listener,
            launcher_renderer=core.LauncherRenderer(view),
            input_source=testing.DummyInputSource(),
        )

        session_cfg = testing.create_dummy_session_config(
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
        )

        with pytest.raises(config.ConnectionError, match="Protocol handshake timed out"):
            app.run(session_cfg)

        assert dummy_conn.is_closed is True
        assert listener.is_closed is True


class TestApplicationTransportComposition:
    """Tests verifying single ITransportRuntime ownership and transport wrapping in Application."""

    def test_application_run__without_injected_listener__creates_and_closes_listener_from_transport_runtime(
        self,
        tmp_path: Path,
    ) -> None:
        """When transport_listener is None, Application uses transport_runtime.create_listener() once."""

        listener = testing.MemoryTransportListener()
        _ = listener.create_client()

        dummy_conn = testing.DummyConnection()
        implant_runtime = testing.DummyImplantRuntime(connection_to_return=dummy_conn)
        transport_runtime = testing.DummyTransportRuntime(
            listener_factory=lambda: listener,
            wrapper=testing.DummyTransportLayer,
        )

        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = implant_runtime
        testing.DummyTransportExtension.runtime_instance = transport_runtime

        i_mgr, t_mgr = _make_managers(testing.DummyImplant)
        view = testing.DummyView()

        app = core.Application(
            core.Router(),
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            launcher_renderer=core.LauncherRenderer(view),
            input_source=testing.DummyInputSource(),
        )

        session_cfg = testing.create_dummy_session_config(
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
        )

        app.run(session_cfg)

        assert len(transport_runtime.created_listeners) == 1
        assert listener.is_closed is True
        assert len(implant_runtime.received_transports) == 1
        assert isinstance(implant_runtime.received_transports[0], testing.DummyTransportLayer)
        assert isinstance(implant_runtime.received_transports[0].underlying, testing.MemoryTransport)
        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()

    def test_application_run__unknown_transport__raises_transport_not_found_error(self, tmp_path: Path) -> None:
        """Application fails fast with TransportNotFoundError when transport kind is unregistered."""

        i_mgr, t_mgr = _make_managers(testing.DummyImplant)
        view = testing.DummyView()
        app = core.Application(
            core.Router(),
            view,
            implant_manager=i_mgr,
            transport_manager=t_mgr,
            session_runner=testing.DummySessionRunner(),
            launcher_renderer=core.LauncherRenderer(view),
            input_source=testing.DummyInputSource(),
            transport_listener=testing.MemoryTransportListener(),
        )
        session_cfg = testing.create_dummy_session_config(
            transport_kind="missing_transport",
            filesystem=contract.ImplantFilesystem.from_root(tmp_path),
        )

        with pytest.raises(config.TransportNotFoundError):
            app.run(session_cfg)

    @pytest.mark.parametrize("failure_stage", ["bootstrap", "wrap", "establish", "create_connection"])
    def test_application_run__setup_failure__closes_active_transport(
        self,
        tmp_path: Path,
        failure_stage: str,
    ) -> None:
        """Application closes active_transport whenever setup fails before entering session loop."""

        listener = testing.MemoryTransportListener()
        client = listener.create_client()
        accepted_box: list[contract.ITransport] = []

        class _FailingBootstrapRuntime(testing.DummyImplantRuntime):
            def bootstrap_stage1(self, transport: contract.ITransport, /) -> None:
                accepted_box.append(transport)
                if failure_stage == "bootstrap":
                    raise RuntimeError("bootstrap failed")

            def create_connection(self, transport: contract.ITransport, /) -> contract.IConnection:
                accepted_box.append(transport)
                if failure_stage == "create_connection":
                    raise RuntimeError("create_connection failed")
                return super().create_connection(transport)

        class _FailingWrapRuntime(testing.DummyTransportRuntime):
            def wrap_transport(self, transport: contract.ITransport, /) -> contract.ITransport:
                accepted_box.append(transport)
                if failure_stage == "wrap":
                    raise RuntimeError("wrap failed")
                return super().wrap_transport(transport)

        wrapped_box: list[testing.DummyTransportLayer] = []

        def _capture_layer(tx: contract.ITransport) -> contract.ITransportLayer:
            layer = testing.DummyTransportLayer(tx)
            if failure_stage == "establish":

                def _fail_establish() -> None:
                    raise RuntimeError("establish failed")

                layer.establish = _fail_establish  # type: ignore[method-assign]
            wrapped_box.append(layer)
            return layer

        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = _FailingBootstrapRuntime()
        testing.DummyTransportExtension.runtime_instance = _FailingWrapRuntime(
            listener_factory=lambda: listener,
            wrapper=_capture_layer,
        )

        try:
            i_mgr, t_mgr = _make_managers(testing.DummyImplant)
            view = testing.DummyView()
            app = core.Application(
                core.Router(),
                view,
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                session_runner=testing.DummySessionRunner(),
                launcher_renderer=core.LauncherRenderer(view),
                input_source=testing.DummyInputSource(),
                transport_listener=listener,
            )
            session_cfg = testing.create_dummy_session_config(
                filesystem=contract.ImplantFilesystem.from_root(tmp_path),
            )

            with pytest.raises(RuntimeError, match=f"{failure_stage} failed"):
                app.run(session_cfg)

            assert listener.is_closed is True
            assert wrapped_box or accepted_box
            if wrapped_box:
                assert wrapped_box[0].is_closed is True
            else:
                assert accepted_box[0].is_closed is True
        finally:
            client.close()
            testing.DummyImplant.reset()
            testing.DummyTransportExtension.reset()

    def test_application_run__after_accept__closes_listener_before_bootstrap_and_handshake(self, tmp_path: Path) -> None:
        """Listener is closed immediately after accepting the first connection, before stage-1 bootstrap."""

        listener = testing.MemoryTransportListener()
        client = listener.create_client()
        listener_closed_at_bootstrap: list[bool] = []
        listener_closed_at_runner: list[bool] = []

        class _CheckingImplantRuntime(testing.DummyImplantRuntime):
            def bootstrap_stage1(self, transport: contract.ITransport, /) -> None:
                listener_closed_at_bootstrap.append(listener.is_closed)
                super().bootstrap_stage1(transport)

        class _CheckingSessionRunner(testing.DummySessionRunner):
            def run(self, session: contract.SessionContext, router: contract.IRouter) -> None:
                listener_closed_at_runner.append(listener.is_closed)
                super().run(session, router)

        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = _CheckingImplantRuntime()

        try:
            i_mgr, t_mgr = _make_managers(testing.DummyImplant)
            view = testing.DummyView()
            app = core.Application(
                core.Router(),
                view,
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                session_runner=_CheckingSessionRunner(),
                launcher_renderer=core.LauncherRenderer(view),
                input_source=testing.DummyInputSource(),
                transport_listener=listener,
            )
            session_cfg = testing.create_dummy_session_config(
                filesystem=contract.ImplantFilesystem.from_root(tmp_path),
            )

            app.run(session_cfg)

            assert listener_closed_at_bootstrap == [True]
            assert listener_closed_at_runner == [True]
            assert listener.is_closed is True
        finally:
            client.close()
            testing.DummyImplant.reset()
            testing.DummyTransportExtension.reset()

    def test_application_run__configured_timeout__applied_before_bootstrap_and_establish(self, tmp_path: Path) -> None:
        """Configured session timeout is applied to incoming_transport before bootstrap_stage1 and establish."""

        listener = testing.MemoryTransportListener()
        client = listener.create_client()
        observed_at_bootstrap: list[float | None] = []
        observed_at_establish: list[float | None] = []

        class _TimeoutCheckingImplantRuntime(testing.DummyImplantRuntime):
            def bootstrap_stage1(self, transport: contract.ITransport, /) -> None:
                observed_at_bootstrap.append(transport.timeout)
                super().bootstrap_stage1(transport)

        class _TimeoutCheckingLayer(testing.DummyTransportLayer):
            def establish(self) -> None:
                observed_at_establish.append(self.underlying.timeout)
                super().establish()

        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyImplant.runtime_instance = _TimeoutCheckingImplantRuntime()
        testing.DummyTransportExtension.runtime_instance = testing.DummyTransportRuntime(
            listener_factory=lambda: listener,
            wrapper=_TimeoutCheckingLayer,
        )

        try:
            i_mgr, t_mgr = _make_managers(testing.DummyImplant)
            view = testing.DummyView()
            app = core.Application(
                core.Router(),
                view,
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                session_runner=testing.DummySessionRunner(),
                launcher_renderer=core.LauncherRenderer(view),
                input_source=testing.DummyInputSource(),
                transport_listener=listener,
            )
            base_cfg = testing.create_dummy_session_config(
                filesystem=contract.ImplantFilesystem.from_root(tmp_path),
            )
            session_cfg = contract.SessionConfig(
                implant=dataclasses.replace(base_cfg.implant, timeout=3.5),
                transport=dataclasses.replace(base_cfg.transport, timeout=3.5),
            )

            app.run(session_cfg)

            assert observed_at_bootstrap == [3.5]
            assert observed_at_establish == [3.5]
        finally:
            client.close()
            testing.DummyImplant.reset()
            testing.DummyTransportExtension.reset()

    def test_application_run__wrapper_close_fails_on_establish_error__still_closes_raw_transport(
        self,
        tmp_path: Path,
    ) -> None:
        """If active_transport.close() fails during establish error cleanup, raw incoming_transport is still closed."""

        listener = testing.MemoryTransportListener()
        client = listener.create_client()
        captured_raw: list[contract.ITransport] = []

        class _BrokenCloseLayer(testing.DummyTransportLayer):
            def establish(self) -> None:
                raise config.ConnectionError("establish boom")

            def close(self) -> None:
                raise RuntimeError("wrapper close failed")

        class _CapturingWrapper(testing.DummyTransportRuntime):
            def wrap_transport(self, transport: contract.ITransport, /) -> contract.ITransport:
                captured_raw.append(transport)
                return _BrokenCloseLayer(transport)

        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        testing.DummyTransportExtension.runtime_instance = _CapturingWrapper(listener_factory=lambda: listener)

        try:
            i_mgr, t_mgr = _make_managers(testing.DummyImplant)
            view = testing.DummyView()
            app = core.Application(
                core.Router(),
                view,
                implant_manager=i_mgr,
                transport_manager=t_mgr,
                session_runner=testing.DummySessionRunner(),
                launcher_renderer=core.LauncherRenderer(view),
                input_source=testing.DummyInputSource(),
                transport_listener=listener,
            )
            session_cfg = testing.create_dummy_session_config(
                filesystem=contract.ImplantFilesystem.from_root(tmp_path),
            )

            with pytest.raises(config.ConnectionError, match="establish boom"):
                app.run(session_cfg)

            assert len(captured_raw) == 1
            assert captured_raw[0].is_closed is True
            assert listener.is_closed is True
        finally:
            client.close()
            testing.DummyImplant.reset()
            testing.DummyTransportExtension.reset()
