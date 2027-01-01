"""Interactive REPL prompt loop, signal trapping, and controller dispatch runner."""

import difflib
from typing import Final, Never

from declusor import config, contract, util

from .request import ControllerRequest

_PROMPT_TEMPLATE: Final[str] = "[{name}] "
_ASCII_CONTROL_CHAR_LIMIT: Final[int] = 32
_ASCII_DEL_CHAR: Final[int] = 0x7F
_C1_CONTROL_CHAR_LIMIT: Final[int] = 0x9F
_CLOSE_MATCH_CUTOFF: Final[float] = 0.6
_INLINE_HELP_FLAGS: Final[frozenset[str]] = frozenset({"-h", "--help"})


class PromptLoop(contract.ISessionRunner):
    """Interactive command-line loop that reads, routes, and dispatches user input.

    Displays a ``[name] `` prefix on each input line. Handles ``KeyboardInterrupt``
    or ``EOFError`` during input (stops the loop) and ``KeyboardInterrupt`` during
    command execution (skips to next iteration). Handles ``ControllerAction.TERMINATE``
    for clean exit without exceptions. ``DeclusorException`` errors are printed to
    the view without terminating the connection.
    """

    def __init__(
        self,
        name: str = config.PROJECT_NAME,
        /,
        *,
        router: contract.IRouter | None = None,
        session: contract.SessionContext | None = None,
    ) -> None:
        """Initialize PromptLoop with a validated prompt prefix name, optional router, and session.

        Args:
            name: Non-empty display name used as prompt prefix (e.g. project name).
            router: Optional router mapping command routes to controller functions.
            session: Optional active ``SessionContext`` encapsulating connection, view, input, and files.

        Raises:
            TypeError: If ``name`` is not a string.
            ValueError: If ``name`` is blank or contains control characters.
        """

        cleaned_name = util.validate_non_empty_string(name, label="Prompt name")

        if any(ord(char) < _ASCII_CONTROL_CHAR_LIMIT or _ASCII_DEL_CHAR <= ord(char) <= _C1_CONTROL_CHAR_LIMIT for char in name):
            raise ValueError("Prompt name cannot contain control characters.")

        self._prompt = _PROMPT_TEMPLATE.format(name=cleaned_name)
        self._router = router
        self._session = session
        self._exit_code: config.ExitCode = config.ExitCode.SUCCESS

    @property
    def session(self) -> contract.SessionContext | None:
        """The active session context, if configured at initialization."""

        return self._session

    @property
    def exit_code(self) -> config.ExitCode:
        """Exit code reflecting whether the most recent run completed cleanly."""

        return self._exit_code

    def run(
        self,
        session: contract.SessionContext | None = None,
        router: contract.IRouter | None = None,
        /,
    ) -> None:
        """Start the interactive prompt loop.

        Blocks until a controller signals termination (e.g. ``call_exit`` returning
        ``ControllerAction.TERMINATE``), the connection closes, or the user sends
        ``KeyboardInterrupt`` / ``EOFError`` at the input prompt.

        Args:
            session: Active session context to drive. Defaults to session provided in constructor.
            router: Router resolving routes to controllers. Defaults to router provided in constructor.

        Raises:
            config.InvalidOperation: If session or router is missing, or if session has no input source.
        """

        active_session = session if session is not None else self._session
        active_router = router if router is not None else self._router

        if active_session is None or active_router is None:
            raise config.InvalidOperation("PromptLoop requires an active session and router.")

        input_source = active_session.input

        if input_source is None:
            raise config.InvalidOperation("PromptLoop requires an active session with an input source.")

        self._exit_code = config.ExitCode.SUCCESS

        while not active_session.connection.is_closed:
            try:
                command_line = self._read_command(input_source)
            except (KeyboardInterrupt, EOFError):
                break

            try:
                action = self._route_command(command_line, active_session, active_router)

                if action == contract.ControllerAction.TERMINATE:
                    break
            except KeyboardInterrupt:
                active_session.view.write_info("Command interrupted.")
                continue
            except config.ConnectionClosed as error:
                self._exit_code = config.ExitCode.FAILURE
                active_session.view.write_error(error)
                break
            except config.DeclusorException as error:
                if not input_source.is_interactive:
                    self._exit_code = config.ExitCode.FAILURE
                active_session.view.write_error(error)

    def _read_command(self, input_source: contract.IInputSource) -> str:
        """Block until the user enters a non-empty command line."""

        while True:
            if command_line := input_source.read_command(self._prompt):
                return command_line

    def _route_command(
        self,
        command_line: str,
        session: contract.SessionContext,
        router: contract.IRouter,
    ) -> contract.ControllerAction:
        """Split ``command_line`` into a route and argument text, then dispatch.

        Args:
            command_line: Raw non-empty operator command line.
            session: Active session context passed to the controller.
            router: Router resolving route names to controller callables.

        Returns:
            ControllerAction indicating whether to continue or terminate the prompt loop.

        Raises:
            config.PromptError: If ``command_line`` produces an empty route.
            config.RouterError: If the route is not registered.
        """

        try:
            route, argument_text = util.split_command_line(command_line)
        except ValueError as error:
            raise config.PromptError(command_line, "empty route") from error

        handler = self._locate_handler(router, route)

        if argument_text in _INLINE_HELP_FLAGS:
            route_help = router.help(route)
            details = "\n\n".join(part for part in (route_help.short, route_help.complement) if part)
            session.view.write_message(details or route)
            return contract.ControllerAction.CONTINUE

        request: ControllerRequest[Never] = ControllerRequest(argument_text) if argument_text else ControllerRequest()
        result = self._invoke_handler(handler, session, request, router=router, route=route)

        if result.message is not None:
            session.view.write_message(result.message)

        return result.action

    @staticmethod
    def _locate_handler(router: contract.IRouter, route: str) -> contract.Controller:
        """Resolve a route handler or raise RouterError with a suggestion hint."""

        try:
            return router.locate(route)
        except config.RouterError as error:
            matches = difflib.get_close_matches(route, router.routes, n=1, cutoff=_CLOSE_MATCH_CUTOFF)

            if matches:
                hint = f"did you mean {matches[0]!r}? Type '{config.CoreRoute.HELP.value}' to list available commands."
            else:
                hint = f"type '{config.CoreRoute.HELP.value}' to list available commands."

            raise config.RouterError(error.route, hint) from error

    @staticmethod
    def _invoke_handler(
        handler: contract.Controller,
        session: contract.SessionContext,
        request: ControllerRequest[Never],
        *,
        router: contract.IRouter,
        route: str,
    ) -> contract.ControllerResult:
        """Invoke a route handler and enrich ParserError with route usage help."""

        try:
            return handler(session, request)
        except config.ParserError as error:
            complement = router.help(route).complement

            if complement:
                raise config.ParserError(f"{error}\n{complement}") from error

            raise
