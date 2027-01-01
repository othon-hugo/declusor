"""Core application lifecycle coordinator and M x N session dependency container."""

import contextlib
import dataclasses
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TYPE_CHECKING

from declusor import config, contract, util

from .compatibility import ensure_session_compatibility
from .router import Router
from .routes import CLEAR_ROUTE, EXIT_ROUTE, create_help_route, normalize_and_validate_routes

if TYPE_CHECKING:
    from .implant import ImplantManager
    from .launcher import LauncherRenderer
    from .transport import TransportManager


class Application:
    """Compose and execute one Declusor server connection.

    Coordinates implant and transport discovery, M x N composition, route
    registration, and transport connection lifecycle, delegating session
    interaction to an injected ``ISessionRunner``.
    """

    def __init__(
        self,
        router: contract.IRouter,
        view: contract.IView,
        /,
        *,
        implant_manager: "ImplantManager",
        transport_manager: "TransportManager",
        launcher_renderer: "LauncherRenderer",
        session_runner: contract.ISessionRunner,
        input_source: contract.IInputSource,
        transport_listener: contract.ITransportListener | None = None,
    ) -> None:
        """Create an application with configured dependencies and session runner.

        Args:
            router: Command router resolving interactive commands.
            view: Presentation view interface.
            implant_manager: Manager holding discovered and registered client implants.
            transport_manager: Manager holding discovered and registered wire transports.
            launcher_renderer: Renderer delivering client bootstrap scripts.
            session_runner: Session runner executing interaction workflows.
            input_source: Operator input source interface.
            transport_listener: Optional listener override (e.g. in-memory test listener).
                When omitted, the active ``ITransportRuntime.create_listener()`` is used.

        Raises:
            TypeError: If any required dependency is ``None``.
        """

        if router is None:
            raise TypeError("Application: 'router' cannot be None.")

        if view is None:
            raise TypeError("Application: 'view' cannot be None.")

        if implant_manager is None:
            raise TypeError("Application: 'implant_manager' cannot be None.")

        if transport_manager is None:
            raise TypeError("Application: 'transport_manager' cannot be None.")

        if launcher_renderer is None:
            raise TypeError("Application: 'launcher_renderer' cannot be None.")

        if session_runner is None:
            raise TypeError("Application: 'session_runner' cannot be None.")

        if input_source is None:
            raise TypeError("Application: 'input_source' cannot be None.")

        self._router = router
        self._view = view
        self._session_runner = session_runner
        self._implant_manager = implant_manager
        self._transport_manager = transport_manager
        self._input_source = input_source
        self._launcher_renderer = launcher_renderer
        self._transport_listener = transport_listener

    @property
    def router(self) -> contract.IRouter:
        """Active command router resolving interactive commands to controller actions."""

        return self._router

    @property
    def view(self) -> contract.IView:
        """Operator presentation view interface."""

        return self._view

    @property
    def implant_manager(self) -> "ImplantManager":
        """Active implant manager managing discovered and registered client implants."""

        return self._implant_manager

    @property
    def transport_manager(self) -> "TransportManager":
        """Active transport manager managing discovered and registered wire transports."""

        return self._transport_manager

    @property
    def session_runner(self) -> contract.ISessionRunner:
        """Active session runner executing prompt workflows."""

        return self._session_runner

    @property
    def input_source(self) -> contract.IInputSource:
        """Operator input source interface reading commands."""

        return self._input_source

    def run(self, session_config: contract.SessionConfig, /) -> None:
        """Run the configured M x N implant and transport server connection.

        Args:
            session_config: Validated M x N implant and transport configuration pair.

        Raises:
            config.ImplantNotFoundError: If the requested implant is not registered.
            config.TransportNotFoundError: If the requested transport is not registered.
            config.IncompatibleSessionError: If the implant/transport/launcher pair is incompatible.
        """

        implant_config = session_config.implant
        transport_config = session_config.transport

        implant_cls = self._implant_manager.get(implant_config.kind)
        transport_cls = self._transport_manager.get(transport_config.kind)
        implant_caps = implant_cls.capabilities()

        ensure_session_compatibility(
            implant_cls,
            transport_cls,
            launcher_kind=implant_config.launcher_kind,
            implant_manager=self._implant_manager,
            transport_manager=self._transport_manager,
        )

        run_router = self._build_session_router(implant_cls.routes)
        transport_runtime = transport_cls.build_runtime(transport_config)
        active_listener = self._transport_listener if self._transport_listener is not None else transport_runtime.create_listener()
        is_silent = implant_config.launcher_output_mode is config.LauncherOutputMode.SILENT
        session_timeout = transport_config.timeout if transport_config.timeout is not None else implant_config.timeout

        with active_listener as listener:
            effective_port = listener.local_port if listener.local_port > 0 else implant_config.port
            effective_connect_host = session_config.connect_host
            client_connector = transport_runtime.render_client_connector(
                implant_caps.target_runtime,
                host=effective_connect_host,
                port=effective_port,
            )
            resolved_implant_config = dataclasses.replace(
                implant_config,
                host=effective_connect_host,
                port=effective_port,
            )
            implant_runtime = implant_cls.build_runtime(resolved_implant_config, client_connector=client_connector)

            self._prepare_completer(run_router, resolved_implant_config)
            self._deliver_launcher(implant_runtime, resolved_implant_config)

            safe_listener_endpoint = util.sanitize_terminal_text(listener.local_endpoint)

            if not is_silent:
                self._view.write_info(
                    f"Listening on {safe_listener_endpoint} ({implant_config.kind}/{transport_config.kind}, "
                    f"{implant_config.launcher_kind.value}). Waiting for connection..."
                )

            self._accept_and_run_session(
                listener,
                transport_runtime,
                implant_runtime,
                router=run_router,
                timeout=session_timeout,
                announce_connection=not is_silent,
                session_metadata=contract.SessionMetadata(
                    implant_name=implant_config.kind,
                    transport_name=transport_config.kind,
                    target_runtime=implant_caps.target_runtime,
                    launcher_kind=implant_config.launcher_kind,
                    listener_endpoint=safe_listener_endpoint,
                ),
            )

    def _prepare_completer(
        self,
        run_router: contract.IRouter,
        implant_config: contract.ImplantConfig[contract.ParsedArguments],
        /,
    ) -> None:
        """Bind route names, positional completion policies, and module directory to the input source."""

        route_completions = {route: run_router.completion_modes(route) for route in run_router.routes}

        self._input_source.setup_completer(
            run_router.routes,
            implant_config.filesystem.assets,
            route_completions,
            implant_config.filesystem.modules,
        )

    def _deliver_launcher(
        self,
        implant_runtime: contract.IImplantRuntime,
        implant_config: contract.ImplantConfig[contract.ParsedArguments],
        /,
    ) -> None:
        """Render and deliver the configured client launcher envelope."""

        delivery = dataclasses.replace(
            implant_runtime.launcher,
            output_mode=implant_config.launcher_output_mode,
            output_path=implant_config.launcher_output_path,
            wrapper_template=implant_config.launcher_wrapper or implant_runtime.launcher.wrapper_template,
        )

        self._launcher_renderer.render(delivery)

        if implant_config.launcher_output_mode is config.LauncherOutputMode.FILE and implant_config.launcher_output_path is not None:
            self._view.write_info(f"Launcher written to {implant_config.launcher_output_path}.")
        elif implant_config.launcher_output_mode is config.LauncherOutputMode.CLIPBOARD:
            self._view.write_info("Launcher copied to system clipboard.")

    def _accept_and_run_session(
        self,
        listener: contract.ITransportListener,
        transport_runtime: contract.ITransportRuntime,
        implant_runtime: contract.IImplantRuntime,
        /,
        *,
        router: contract.IRouter,
        timeout: float | None = None,
        announce_connection: bool = False,
        session_metadata: contract.SessionMetadata | None = None,
    ) -> None:
        """Accept one incoming transport, apply the configured transport runtime, and run the session."""

        incoming_transport = listener.accept(timeout=timeout)
        active_transport = incoming_transport

        try:
            listener.close()

            if timeout is not None:
                incoming_transport.timeout = timeout

            implant_runtime.bootstrap_stage1(incoming_transport)

            active_transport = transport_runtime.wrap_transport(incoming_transport)
            active_transport.establish()

            connection = implant_runtime.create_connection(active_transport)
        except BaseException:
            with contextlib.suppress(Exception):
                active_transport.close()

            if incoming_transport is not active_transport:
                with contextlib.suppress(Exception):
                    incoming_transport.close()
            raise

        with connection:
            connection.handshake()
            peer_address = util.sanitize_terminal_text(connection.peer_address)

            if announce_connection:
                self._view.write_success(f"Session established with {peer_address}. Type 'help' for available commands.")

            transport_metadata = MappingProxyType(dict(active_transport.metadata))
            metadata = (
                dataclasses.replace(
                    session_metadata,
                    started_at=datetime.now(UTC),
                    transport_metadata=transport_metadata,
                )
                if session_metadata is not None
                else contract.SessionMetadata(transport_metadata=transport_metadata)
            )
            session = contract.SessionContext(
                connection=connection,
                view=self._view,
                implant_processor=implant_runtime.processor,
                input_source=self._input_source,
                metadata=metadata,
            )

            self._session_runner.run(session, router)

        if announce_connection:
            self._view.write_info(f"Session with {peer_address} closed.")

    def _build_session_router(self, implant_routes: contract.RouteTable, /) -> contract.IRouter:
        """Build an isolated per-run router copying base routes plus core and implant registrations."""

        run_router = Router()

        for existing_route in self._router.routes:
            run_router.connect(
                existing_route,
                contract.RouteRegistration(
                    self._router.locate(existing_route),
                    self._router.help(existing_route),
                    self._router.completion_modes(existing_route),
                ),
            )

        validated_implant_routes = normalize_and_validate_routes(implant_routes, owner_label="Implants")

        registrations: dict[str, contract.RouteRegistration] = {
            config.CoreRoute.HELP.value: create_help_route(run_router),
            config.CoreRoute.EXIT.value: EXIT_ROUTE,
            config.CoreRoute.CLEAR.value: CLEAR_ROUTE,
            **validated_implant_routes,
        }

        existing_routes = {route.strip() for route in run_router.routes}

        for route in registrations:
            if route in existing_routes:
                raise config.DuplicateRouteError(route, "route already exists.")

        for route, registration in registrations.items():
            run_router.connect(route, registration)

        return run_router
