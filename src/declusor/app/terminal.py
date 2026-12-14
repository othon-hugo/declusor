"""Interactive terminal application bootstrap factory."""

from collections.abc import Sequence
from pathlib import Path

from declusor import contract, core


def create_terminal_application(
    implant_search_dirs: Sequence[Path] | None = None,
    transport_search_dirs: Sequence[Path] | None = None,
    *,
    router: contract.IRouter,
    view: contract.IView,
    input_source: contract.IInputSource,
    session_runner: contract.ISessionRunner,
    implant_manager: core.ImplantManager,
    transport_manager: core.TransportManager,
    launcher_renderer: core.LauncherRenderer,
    transport_listener: contract.ITransportListener | None = None,
) -> core.Application:
    """Create an Application wired with terminal components and optional extension discovery.

    Args:
        implant_search_dirs: Optional sequence of paths to search for additional implants.
            Discovery is only invoked when explicitly provided.
        transport_search_dirs: Optional sequence of paths to search for additional transports.
            Discovery is only invoked when explicitly provided.
        router: Command router instance.
        view: Presentation view interface.
        input_source: Operator input source interface.
        session_runner: Session runner executing interaction workflows.
        implant_manager: Implant manager instance.
        transport_manager: Transport manager instance.
        launcher_renderer: Renderer responsible for delivering client launchers.
        transport_listener: Optional listener override (e.g. in-memory test listener).

    Returns:
        Fully composed ``core.Application`` ready to execute.
    """

    if implant_search_dirs is not None:
        implant_manager.discover(implant_search_dirs)

    if transport_search_dirs is not None:
        transport_manager.discover(transport_search_dirs)

    return core.Application(
        router,
        view,
        implant_manager=implant_manager,
        transport_manager=transport_manager,
        session_runner=session_runner,
        input_source=input_source,
        transport_listener=transport_listener,
        launcher_renderer=launcher_renderer,
    )
