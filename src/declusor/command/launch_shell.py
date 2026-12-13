"""Interactive reverse shell streaming command and session launch DTO."""

from dataclasses import dataclass

from declusor import config, contract, util

from .base import render_encoded_command, suspend_timeout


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
        """Initialize the interactive shell command."""

        super().__init__()

        self._dto = dto
        self._stop_event = util.TaskEvent()
        self._task_pool = util.TaskPool(self._stop_event)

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
        """Validate session input availability and start the background output streamer."""

        if session.input is None:
            raise config.InvalidOperation("Interactive shell requires an active input source.")

        self._stop_event.clear()
        self._task_pool = util.TaskPool(self._stop_event)

        output_streamer = self._create_shell_output_handler(
            session.connection,
            session.view,
        )

        self._task_pool.add_task(output_streamer, name="shell_output_streamer")
        self._task_pool.start_all()

    def read_response(self, session: contract.SessionContext, /) -> None:
        """Forward operator input from the input source to the remote client until interrupted."""

        if session.input is None:
            self._shutdown_tasks()
            raise config.InvalidOperation("Interactive shell requires an active input source.")

        input_forwarder = self._create_shell_input_handler(
            session.connection,
            session.input,
        )

        try:
            if self._dto.banner:
                session.view.write_message(self._dto.banner)

            input_forwarder(self._stop_event)
        except KeyboardInterrupt:
            session.view.write_message("[keyboard interrupt received]")
        except EOFError:
            session.view.write_message("[interactive shell terminated]")
        finally:
            self._shutdown_tasks()

        for error in self._task_pool.errors:
            session.view.write_error(error)

    def _shutdown_tasks(self) -> None:
        """Signal and drain background shell streaming threads."""

        self._task_pool.stop()

        for _ in self._task_pool.return_all(config.SHELL_SHUTDOWN_TIMEOUT_SECONDS):
            pass

    def _create_shell_input_handler(
        self,
        connection: contract.IConnection,
        input_source: contract.IInputSource,
        /,
    ) -> util.TaskHandler:
        """Return a TaskHandler that reads lines from input source and sends them over the connection."""

        def _handle_request(stop_event: util.TaskEvent) -> None:
            """Read raw command input from operator and write encoded payload to connection."""

            while not stop_event.is_set():
                command_request = input_source.read_raw()

                if connection.is_closed:
                    stop_event.set()
                    break

                if command_request:
                    payload = render_encoded_command(
                        connection.renderer,
                        config.OperationCode.EXEC_COMMAND,
                        command_request,
                    )

                    try:
                        connection.write(payload)
                    except (config.ConnectionClosed, config.ConnectionError):
                        stop_event.set()
                        break

        return _handle_request

    def _create_shell_output_handler(
        self,
        connection: contract.IConnection,
        view: contract.IView,
        /,
    ) -> util.TaskHandler:
        """Return a TaskHandler that streams client output to the view."""

        def _handle_response(stop_event: util.TaskEvent) -> None:
            """Stream incoming connection chunks to operator presentation view."""

            with suspend_timeout(connection):
                while not stop_event.is_set():
                    try:
                        for chunk in connection.read():
                            view.write_binary_data(chunk)
                    except config.ConnectionClosed:
                        stop_event.set()
                        break
                    except config.ConnectionError as error:
                        view.write_error(error)
                        stop_event.set()
                        break

        return _handle_response
