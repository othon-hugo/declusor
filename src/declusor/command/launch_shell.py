"""Interactive reverse shell streaming command and session launch DTO."""

import contextlib
from dataclasses import dataclass
from enum import Enum
from typing import Final

from declusor import config, contract, util

from .base import render_encoded_command

_STREAMER_THREAD_NAME: Final[str] = "shell_output_streamer"
_MISSING_INPUT_MESSAGE: Final[str] = "Interactive shell requires an active input source."
_KEYBOARD_INTERRUPT_MESSAGE: Final[str] = "[keyboard interrupt received]"
_TERMINATED_MESSAGE: Final[str] = "[interactive shell terminated]"
_EMPTY_READ_BACKOFF_SECONDS: Final[float] = 0.01
_SHELL_POLL_TIMEOUT_SECONDS: Final[float] = 0.2


class _ShellState(Enum):
    """Explicit lifecycle states guarding interactive shell execution."""

    IDLE = "idle"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True)
class LaunchShellDTO:
    """Data transfer object configuring an interactive shell session."""

    banner: str | None = None
    """Optional informational banner message displayed upon entering shell mode."""


class LaunchShell(contract.ICommand):
    """Open an interactive bidirectional shell session with the remote client.

    Spawns a background thread to stream output from the client while the main
    thread reads and forwards the operator's keystrokes. Both threads share a
    cooperative ``TaskEvent`` stop-flag. A ``KeyboardInterrupt`` (Ctrl-C) cleanly
    shuts down the streaming task and returns control to the REPL prompt loop.
    """

    def __init__(self, dto: LaunchShellDTO, /) -> None:
        """Initialize the interactive shell command.

        Args:
            dto: Validated shell launch configuration.

        Raises:
            TypeError: If ``dto`` is ``None``.
        """

        if dto is None:
            raise TypeError("LaunchShell: 'dto' cannot be None.")

        super().__init__()

        self._dto = dto
        self._state = _ShellState.IDLE
        self._banner_written = False
        self._stop_event = util.TaskEvent()
        self._task_pool = util.TaskPool(self._stop_event)
        self._turn_lock = util.TaskLock()
        self._pending_turns = 0

    @property
    def stop_event(self) -> util.TaskEvent:
        """Cooperative stop event signaled when the interactive shell terminates."""

        return self._stop_event

    @property
    def is_running(self) -> bool:
        """Return True if any background shell streaming task is currently active."""

        return self._task_pool.is_running

    @property
    def errors(self) -> list[Exception]:
        """Return exceptions captured by background shell streaming tasks."""

        return self._task_pool.errors

    def send_request(self, session: contract.SessionContext, /) -> None:
        """Validate session input availability, emit banner, and start the output streamer.

        Args:
            session: Active session context containing connection, view, and input source.

        Raises:
            config.InvalidOperation: If input source is missing or shell is already running.
        """

        if session.input is None:
            raise config.InvalidOperation(_MISSING_INPUT_MESSAGE)

        if self._state is _ShellState.RUNNING:
            raise config.InvalidOperation("Interactive shell is already running.")

        self._emit_banner_once(session.view)

        self._stop_event.clear()
        self._task_pool = util.TaskPool(self._stop_event)

        output_streamer = self._create_shell_output_handler(
            session.connection,
            session.view,
        )

        self._task_pool.add_task(output_streamer, name=_STREAMER_THREAD_NAME)
        self._state = _ShellState.RUNNING
        self._task_pool.start_all()

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Forward operator input from the input source to the remote client until interrupted.

        Args:
            session: Active session context containing connection, view, and input source.

        Raises:
            config.InvalidOperation: If session has no active input source.
        """

        if session.input is None:
            self._shutdown_tasks(session.connection)
            raise config.InvalidOperation(_MISSING_INPUT_MESSAGE)

        input_forwarder = self._create_shell_input_handler(
            session.connection,
            session.input,
            view=session.view,
        )

        try:
            self._emit_banner_once(session.view)
            input_forwarder(self._stop_event)
        except KeyboardInterrupt:
            session.view.write_message(_KEYBOARD_INTERRUPT_MESSAGE)
        except EOFError:
            session.view.write_message(_TERMINATED_MESSAGE)
        finally:
            self._shutdown_tasks(session.connection)

        for error in self._task_pool.errors:
            session.view.write_error(error)

    def _emit_banner_once(self, view: contract.IView) -> None:
        """Emit the optional shell banner at most once per command instance."""

        if self._dto.banner and not self._banner_written:
            view.write_message(self._dto.banner)
            self._banner_written = True

    def _shutdown_tasks(self, connection: contract.IConnection | None = None) -> None:
        """Signal and drain background shell streaming threads, closing wedged connections."""

        for _ in self._task_pool.return_all(config.SHELL_SHUTDOWN_TIMEOUT_SECONDS):
            pass

        timed_out = any(isinstance(err, TimeoutError) for err in self._task_pool.errors) or self._task_pool.is_running

        if timed_out and connection is not None:
            with contextlib.suppress(config.DeclusorException, OSError):
                connection.close()

            self._task_pool.wait_all(timeout=0.5)

        self._state = _ShellState.STOPPED

    def _create_shell_input_handler(
        self,
        connection: contract.IConnection,
        input_source: contract.IInputSource,
        /,
        *,
        view: contract.IView | None = None,
    ) -> util.TaskHandler:
        """Return a TaskHandler that reads lines from input source and sends them over the connection."""

        def _handle_request(stop_event: util.TaskEvent) -> None:
            """Read raw command input from operator and write encoded payload to connection."""

            while not stop_event.is_set():
                command_request = input_source.read_raw()

                if connection.is_closed:
                    stop_event.set()
                    break

                if not command_request:
                    continue

                payload = render_encoded_command(
                    connection.renderer,
                    config.OperationCode.EXEC_COMMAND,
                    command_request,
                )

                with self._turn_lock:
                    self._pending_turns += 1

                try:
                    connection.write(payload)
                except config.ConnectionClosed:
                    with self._turn_lock:
                        self._pending_turns = max(0, self._pending_turns - 1)
                    stop_event.set()
                    break
                except config.ConnectionError as error:
                    with self._turn_lock:
                        self._pending_turns = max(0, self._pending_turns - 1)
                    if view is not None:
                        view.write_error(error)
                    stop_event.set()
                    break

        return _handle_request

    def _create_shell_output_handler(
        self,
        connection: contract.IConnection,
        view: contract.IView,
        /,
    ) -> util.TaskHandler:
        """Return a TaskHandler that streams client output to the view without breaking framing."""

        def _handle_response(stop_event: util.TaskEvent) -> None:
            """Poll when idle and drain active turns cleanly before honoring stop_event."""

            previous_timeout = connection.timeout

            try:
                while not stop_event.is_set():
                    with self._turn_lock:
                        has_pending = self._pending_turns > 0

                    connection.timeout = None if has_pending else _SHELL_POLL_TIMEOUT_SECONDS
                    yielded_any = False

                    try:
                        yielded_any = _stream_response_chunks(connection, view, stop_event)
                    except config.ConnectionTimeoutError as error:
                        if not has_pending and not yielded_any:
                            continue
                        view.write_error(error)
                        stop_event.set()
                        break
                    except config.ConnectionClosed:
                        stop_event.set()
                        break
                    except config.ConnectionError as error:
                        view.write_error(error)
                        stop_event.set()
                        break

                    if has_pending or yielded_any:
                        with self._turn_lock:
                            self._pending_turns = max(0, self._pending_turns - 1)

                    if not yielded_any:
                        stop_event.wait(timeout=_EMPTY_READ_BACKOFF_SECONDS)
            finally:
                if not connection.is_closed:
                    with contextlib.suppress(config.ConnectionClosed, config.ConnectionError):
                        connection.timeout = previous_timeout

        return _handle_response


def _stream_response_chunks(
    connection: contract.IConnection,
    view: contract.IView,
    stop_event: util.TaskEvent,
) -> bool:
    """Drain one complete response turn from ``connection`` so framing stays synchronized."""

    yielded_any = False

    for chunk in connection.read():
        yielded_any = True

        if not stop_event.is_set():
            sanitized = util.sanitize_terminal_stream(chunk)
            if sanitized:
                view.write_binary_data(sanitized)

    return yielded_any
