"""CLI entrypoint configuring argument parser, implant/transport managers, and runtime bootstrap."""

import contextlib
import dataclasses
import signal
import sys
import threading
from collections.abc import Generator, Sequence
from types import FrameType
from typing import TextIO

from declusor import app, config, contract, core, presentation


@dataclasses.dataclass(frozen=True, slots=True)
class RuntimeDependencies:
    """Optional dependency overrides injected into the composition root.

    Any field left as ``None`` is lazily constructed with its production default
    inside the selected execution mode runner.
    """

    implant_manager: core.ImplantManager | None = None
    """Pre-configured implant manager instance."""

    transport_manager: core.TransportManager | None = None
    """Pre-configured transport manager instance."""

    transport_listener: contract.ITransportListener | None = None
    """Optional listener override accepting incoming client transport connections."""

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

    Discovers implants and transports, parses command-line arguments via
    ``DeclusorParser``, delegates execution to the configured mode runner, and
    maps exceptions to deterministic process exit codes (0, 1, 2).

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
        _trap_sigterm(),
    ):
        try:
            return _dispatch_mode(args, deps, error_stream)
        except config.ParserError as error:
            print(f"parser error: {error}", file=error_stream)
            print(f"hint: run '{config.PROJECT_NAME} --help' for usage.", file=error_stream)
            return config.ExitCode.USAGE_ERROR
        except config.IncompatibleSessionError as error:
            print(f"compatibility error: {error}", file=error_stream)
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
    """Discover implants and transports, parse CLI arguments, and dispatch to the execution mode."""

    implant_manager = deps.implant_manager if deps.implant_manager is not None else core.ImplantManager().discover()
    transport_manager = deps.transport_manager if deps.transport_manager is not None else core.TransportManager().discover()

    parser = core.DeclusorParser(config.PROJECT_NAME, config.PROJECT_DESCRIPTION)
    session_config = parser.parse(implant_manager, transport_manager, args)

    match session_config.implant.mode:
        case config.ExecutionMode.CLI:
            return _run_cli(session_config, implant_manager, transport_manager, deps)
        case _:
            print(f"Execution mode {session_config.implant.mode.value!r} is not supported.", file=error_stream)
            return config.ExitCode.FAILURE


def _run_cli(
    session_config: contract.SessionConfig,
    implant_manager: core.ImplantManager,
    transport_manager: core.TransportManager,
    deps: RuntimeDependencies,
    /,
) -> config.ExitCode:
    """Lazily wire terminal defaults, assemble the CLI application, and execute it."""

    router = deps.router if deps.router is not None else core.Router()
    view = deps.view if deps.view is not None else presentation.TerminalView()
    launcher_renderer = deps.launcher_renderer if deps.launcher_renderer is not None else core.LauncherRenderer(view)
    session_runner = deps.session_runner if deps.session_runner is not None else presentation.PromptLoop(config.PROJECT_NAME)

    with contextlib.ExitStack() as stack:
        if deps.input_source is not None:
            input_source = deps.input_source
        else:
            terminal_input = stack.enter_context(presentation.TerminalInputSource())
            if config.USER_IMPLANTS_DIR is not None:
                terminal_input.enable_history(config.USER_IMPLANTS_DIR.parent / "history")
            input_source = terminal_input

        terminal_app = app.create_terminal_application(
            implant_manager=implant_manager,
            transport_manager=transport_manager,
            transport_listener=deps.transport_listener,
            launcher_renderer=launcher_renderer,
            router=router,
            view=view,
            input_source=input_source,
            session_runner=session_runner,
        )

        terminal_app.run(session_config)

    return session_runner.exit_code


@contextlib.contextmanager
def _trap_sigterm() -> Generator[None]:
    """Translate SIGTERM into KeyboardInterrupt on the main thread for deterministic teardown."""

    if "SIGTERM" not in signal.__dict__ or threading.current_thread() is not threading.main_thread():
        yield
        return

    def _handle_sigterm(signum: int, frame: FrameType | None) -> None:
        """Raise KeyboardInterrupt so active context managers unwind cleanly."""

        del signum, frame
        raise KeyboardInterrupt

    previous_handler = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, _handle_sigterm)

    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous_handler)


def _map_system_exit(error: SystemExit, error_stream: TextIO, /) -> config.ExitCode:
    """Translate a SystemExit exception into a deterministic ExitCode."""

    match error.code:
        case None:
            return config.ExitCode.SUCCESS
        case bool() as flag:
            return config.ExitCode.FAILURE if flag else config.ExitCode.SUCCESS
        case int() as code:
            return config.ExitCode(code) if code in config.ExitCode else config.ExitCode.FAILURE
        case _:
            print(error.code, file=error_stream)
            return config.ExitCode.FAILURE
