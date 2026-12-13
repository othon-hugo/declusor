"""CLI entrypoint configuring argument parser, plugin manager, and runtime bootstrap."""

import contextlib
import dataclasses
import sys
from collections.abc import Sequence
from typing import TextIO

from declusor import app, config, contract, core, presentation, transport


@dataclasses.dataclass(frozen=True, slots=True)
class RuntimeDependencies:
    """Optional dependency overrides injected into the composition root.

    Any field left as ``None`` is lazily constructed with its production default
    inside the selected execution mode runner.
    """

    plugin_manager: core.PluginManager | None = None
    """Pre-configured plugin manager instance."""

    transport_listener: contract.ITransportListener | None = None
    """Listener accepting incoming client transport connections."""

    launcher_renderer: core.LauncherRenderer | None = None
    """Renderer responsible for delivering client launchers."""

    router: contract.IRouter | None = None
    """Command router resolving prompt input to controller actions."""

    view: contract.IView | None = None
    """Presentation view interface handling operator output."""

    input_source: contract.IInputSource | None = None
    """Operator input source interface."""

    session_runner: contract.ISessionRunner | None = None
    """Session runner executing prompt workflows."""


def run(
    argv: Sequence[str] | None = None,
    *,
    dependencies: RuntimeDependencies | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> config.ExitCode:
    """Main application composition root and entry point.

    Discovers plugins, parses command-line arguments via DeclusorParser,
    delegates execution to the configured mode runner, and maps exceptions
    to deterministic process exit codes (0, 1, 2).

    Args:
        argv: Optional command-line argument list. Defaults to ``sys.argv[1:]``.
        dependencies: Optional dependency overrides for headless or test orchestration.
        stdout: Optional text stream for standard output. Defaults to ``sys.stdout``.
        stderr: Optional text stream for error output. Defaults to ``sys.stderr``.

    Returns:
        Process exit code. ``0`` for success, ``1`` for runtime error, ``2`` for usage error.
    """

    args = list(argv) if argv is not None else sys.argv[1:]
    error_stream = stderr if stderr is not None else sys.stderr
    deps = dependencies if dependencies is not None else RuntimeDependencies()

    with (
        contextlib.redirect_stdout(stdout) if stdout is not None else contextlib.nullcontext(),
        contextlib.redirect_stderr(error_stream) if stderr is not None else contextlib.nullcontext(),
    ):
        try:
            return _dispatch_mode(args, deps, error_stream)
        except config.ParserError as error:
            print(f"parser error: {error}", file=error_stream)
            return config.ExitCode.USAGE_ERROR
        except config.DeclusorException as error:
            print(f"declusor error: {error}", file=error_stream)
            return config.ExitCode.FAILURE
        except KeyboardInterrupt:
            return config.ExitCode.SUCCESS
        except SystemExit as error:
            return _map_system_exit(error, error_stream)


def _dispatch_mode(
    args: Sequence[str],
    deps: RuntimeDependencies,
    error_stream: TextIO,
    /,
) -> config.ExitCode:
    """Discover plugins, parse CLI arguments, and dispatch to the selected execution mode."""

    plugin_manager = deps.plugin_manager if deps.plugin_manager is not None else core.PluginManager().discover()

    parser = core.DeclusorParser(config.PROJECT_NAME, config.PROJECT_DESCRIPTION)
    plugin_config = parser.parse(plugin_manager, args)

    match plugin_config.mode:
        case config.ExecutionMode.CLI:
            _run_cli(plugin_config, plugin_manager, deps)
            return config.ExitCode.SUCCESS
        case _:
            print(f"Execution mode {plugin_config.mode.value!r} is not supported.", file=error_stream)
            return config.ExitCode.FAILURE


def _run_cli(
    plugin_config: contract.PluginConfig[contract.ParsedArguments],
    plugin_manager: core.PluginManager,
    deps: RuntimeDependencies,
    /,
) -> None:
    """Lazily wire terminal defaults, assemble the CLI application, and execute it."""

    router = deps.router if deps.router is not None else core.Router()
    view = deps.view if deps.view is not None else presentation.TerminalView()
    launcher_renderer = deps.launcher_renderer if deps.launcher_renderer is not None else core.LauncherRenderer(view)
    session_runner = deps.session_runner if deps.session_runner is not None else presentation.PromptLoop(config.PROJECT_NAME)
    input_source = deps.input_source if deps.input_source is not None else presentation.TerminalInputSource()
    transport_listener = (
        deps.transport_listener
        if deps.transport_listener is not None
        else transport.TcpListener(
            plugin_config.host,
            plugin_config.port,
        )
    )

    owns_listener = deps.transport_listener is None

    try:
        terminal_app = app.create_terminal_application(
            plugin_manager=plugin_manager,
            transport_listener=transport_listener,
            launcher_renderer=launcher_renderer,
            router=router,
            view=view,
            input_source=input_source,
            session_runner=session_runner,
        )

        terminal_app.run(plugin_config)
    except BaseException:
        if owns_listener:
            with contextlib.suppress(Exception):
                transport_listener.close()

        raise


def _map_system_exit(error: SystemExit, error_stream: TextIO, /) -> config.ExitCode:
    """Translate a SystemExit exception into a deterministic ExitCode."""

    match error.code:
        case None:
            return config.ExitCode.SUCCESS
        case int() as code if code in config.ExitCode:
            return config.ExitCode(code)
        case _:
            print(error.code, file=error_stream)
            return config.ExitCode.FAILURE
