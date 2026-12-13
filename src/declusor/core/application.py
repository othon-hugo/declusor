"""Core application lifecycle coordinator and dependency container."""

import contextlib
import dataclasses
from typing import TYPE_CHECKING

from declusor import config, contract, transport

from .routes import EXIT_ROUTE, create_help_route, normalize_and_validate_routes

if TYPE_CHECKING:
    from .launcher import LauncherRenderer
    from .plugin import PluginManager


class Application:
    """Compose and execute one Declusor server connection.

    Coordinates plugin discovery, route registration, and transport connection
    lifecycle, delegating session interaction to an injected ``ISessionRunner``.
    """

    def __init__(
        self,
        router: contract.IRouter,
        view: contract.IView,
        /,
        *,
        plugin_manager: "PluginManager",
        launcher_renderer: "LauncherRenderer",
        session_runner: contract.ISessionRunner,
        input_source: contract.IInputSource,
        transport_listener: contract.ITransportListener,
    ) -> None:
        """Create an application with configured dependencies and session runner.

        Raises:
            TypeError: If any required dependency is ``None``.
        """

        if router is None:
            raise TypeError("Application: 'router' cannot be None.")

        if view is None:
            raise TypeError("Application: 'view' cannot be None.")

        if plugin_manager is None:
            raise TypeError("Application: 'plugin_manager' cannot be None.")

        if launcher_renderer is None:
            raise TypeError("Application: 'launcher_renderer' cannot be None.")

        if session_runner is None:
            raise TypeError("Application: 'session_runner' cannot be None.")

        if input_source is None:
            raise TypeError("Application: 'input_source' cannot be None.")

        if transport_listener is None:
            raise TypeError("Application: 'transport_listener' cannot be None.")

        self._router = router
        self._view = view
        self._session_runner = session_runner
        self._plugin_manager = plugin_manager
        self._input_source = input_source
        self._launcher_renderer = launcher_renderer
        self._transport_listener = transport_listener
        self._route_plugin_name: str | None = None

    @property
    def router(self) -> contract.IRouter:
        """Active command router resolving interactive commands to controller actions."""

        return self._router

    @property
    def view(self) -> contract.IView:
        """Operator presentation view interface."""

        return self._view

    @property
    def plugin_manager(self) -> "PluginManager":
        """Active plugin manager managing discovered and registered client plugins."""

        return self._plugin_manager

    @property
    def session_runner(self) -> contract.ISessionRunner:
        """Active session runner executing prompt workflows."""

        return self._session_runner

    @property
    def input_source(self) -> contract.IInputSource:
        """Operator input source interface reading commands."""

        return self._input_source

    def run(self, plugin_config: contract.PluginConfig[contract.ParsedArguments], /) -> None:
        """Run the configured server connection."""

        PluginExtension = self._plugin_manager.get(plugin_config.kind)

        self._ensure_routes_connected(PluginExtension)
        plugin_runtime = PluginExtension.build_runtime(plugin_config)

        self._prepare_completer(plugin_config)
        self._deliver_launcher(plugin_runtime, plugin_config)
        self._accept_and_run_session(plugin_runtime, plugin_config)

    def _ensure_routes_connected(self, plugin_extension: contract.PluginExtensionType, /) -> None:
        """Connect core and plugin routes once, rejecting reconfiguration for another plugin."""

        if self._route_plugin_name is None:
            self._connect_routes(plugin_extension.routes)
            self._route_plugin_name = plugin_extension.name
            return

        if self._route_plugin_name != plugin_extension.name:
            raise config.InvalidOperation(
                f"Application routes are already configured for plugin {self._route_plugin_name!r}. "
                f"Create a new Application to use {plugin_extension.name!r}."
            )

    def _prepare_completer(self, plugin_config: contract.PluginConfig[contract.ParsedArguments], /) -> None:
        """Bind route names and completion policies to the active input source."""

        route_completions = {route: self._router.completion_mode(route) for route in self._router.routes}

        self._input_source.setup_completer(
            self._router.routes,
            plugin_config.filesystem.assets,
            route_completions,
        )

    def _deliver_launcher(
        self,
        plugin_runtime: contract.IPluginRuntime,
        plugin_config: contract.PluginConfig[contract.ParsedArguments],
        /,
    ) -> None:
        """Render and deliver the configured client launcher envelope."""

        delivery = dataclasses.replace(
            plugin_runtime.launcher,
            output_mode=plugin_config.launcher_output_mode,
            output_path=plugin_config.launcher_output_path,
            wrapper_template=plugin_config.launcher_wrapper or plugin_runtime.launcher.wrapper_template,
        )

        self._launcher_renderer.render(delivery)

    def _accept_and_run_session(
        self,
        plugin_runtime: contract.IPluginRuntime,
        plugin_config: contract.PluginConfig[contract.ParsedArguments],
        /,
    ) -> None:
        """Accept one incoming transport, apply the configured transport layer, and run the session."""

        with self._transport_listener as listener:
            incoming_transport = listener.accept()
            active_transport = incoming_transport

            try:
                active_transport = transport.wrap_transport(
                    incoming_transport,
                    plugin_config.transport_layer,
                    key=plugin_config.transport_key,
                )
                active_transport.establish()
                connection = plugin_runtime.create_connection(active_transport)
            except BaseException:
                with contextlib.suppress(Exception):
                    active_transport.close()
                raise

            with connection:
                connection.handshake()

                session = contract.SessionContext(
                    connection=connection,
                    view=self._view,
                    plugin_processor=plugin_runtime.processor,
                    input_source=self._input_source,
                )

                self._session_runner.run(session, self._router)

    def _connect_routes(self, plugin_routes: contract.RouteTable, /) -> None:
        """Compose official routes with plugin routes and register the result."""

        validated_plugin_routes = normalize_and_validate_routes(plugin_routes, owner_label="Plugins")

        registrations: dict[str, contract.RouteRegistration] = {
            config.CoreRoute.HELP.value: create_help_route(self._router),
            config.CoreRoute.EXIT.value: EXIT_ROUTE,
            **validated_plugin_routes,
        }

        existing_routes = {route.strip() for route in self._router.routes}

        for route in registrations:
            if route in existing_routes:
                raise config.DuplicateRouteError(route, "route already exists.")

        for route, registration in registrations.items():
            self._router.connect(route, registration)
