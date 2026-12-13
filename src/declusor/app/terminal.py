"""Interactive terminal application bootstrap factory."""

from collections.abc import Sequence
from pathlib import Path

from declusor import contract, core


def create_terminal_application(
    search_dirs: Sequence[Path] | None = None,
    *,
    router: contract.IRouter,
    view: contract.IView,
    input_source: contract.IInputSource,
    session_runner: contract.ISessionRunner,
    plugin_manager: core.PluginManager,
    launcher_renderer: core.LauncherRenderer,
    transport_listener: contract.ITransportListener,
) -> core.Application:
    """Create an Application wired with terminal components and optional plugin discovery.

    Args:
        search_dirs: Optional sequence of paths to search for additional plugins.
            Discovery is only invoked when ``search_dirs`` is explicitly provided.
        router: Command router instance.
        view: Presentation view interface.
        input_source: Operator input source interface.
        session_runner: Session runner executing interaction workflows.
        plugin_manager: Plugin manager instance.
        launcher_renderer: Renderer responsible for delivering client launchers.
        transport_listener: Listener accepting incoming client transport connections.

    Returns:
        Fully composed ``core.Application`` ready to execute.
    """

    if search_dirs is not None:
        plugin_manager.discover(search_dirs)

    return core.Application(
        router,
        view,
        plugin_manager=plugin_manager,
        session_runner=session_runner,
        input_source=input_source,
        transport_listener=transport_listener,
        launcher_renderer=launcher_renderer,
    )
