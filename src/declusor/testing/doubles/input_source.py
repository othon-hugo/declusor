"""Deterministic input source double simulating queued operator input."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from declusor import config, contract, util

from .view import DummyView


class DummyInputSource(contract.IInputSource):
    """Fully-typed in-memory input source simulating operator input."""

    def __init__(self, inputs: Sequence[str] | None = None, *, is_interactive: bool = True) -> None:
        """Initialize input source double with optional pre-queued input lines."""

        self._inputs: deque[str] = deque(inputs) if inputs is not None else deque()
        self._is_interactive = is_interactive
        self.input_exception: BaseException | None = None
        self.prompts: list[str] = []
        self.completer_configured: bool = False
        self.completer_routes: Sequence[str] = ()
        self.completer_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None = None
        self.completer_assets_dir: Path | None = None
        self.completer_modules_dir: Path | None = None

    @property
    def is_interactive(self) -> bool:
        """Return whether this test double simulates an interactive terminal."""

        return self._is_interactive

    def setup_completer(
        self,
        command_routes: Sequence[str],
        assets_dir: Path | None = None,
        route_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None = None,
        modules_dir: Path | None = None,
        /,
    ) -> None:
        """Record completer setup parameters for test assertion."""

        self.completer_configured = True
        self.completer_routes = command_routes
        self.completer_assets_dir = assets_dir
        self.completer_completions = route_completions
        self.completer_modules_dir = modules_dir

    def feed_inputs(self, *lines: str) -> None:
        """Enqueue simulated input lines for read_command and read_raw."""

        self._inputs.extend(lines)

    def read_command(self, prompt: str = "", /) -> str:
        """Return the next queued stripped input line or empty string if queue is empty."""

        self._prepare_read(prompt)

        if not self._inputs:
            return ""

        return self._inputs.popleft().strip()

    def read_raw(self, prompt: str = "", /) -> str:
        """Return the next queued input line or newline if queue is empty."""

        self._prepare_read(prompt)

        if not self._inputs:
            return "\n"

        return self._ensure_newline(self._inputs.popleft())

    def _prepare_read(self, prompt: str) -> None:
        """Record prompt and raise any one-shot configured input exception."""

        self.prompts.append(prompt)

        if self.input_exception is not None:
            exc = self.input_exception
            self.input_exception = None
            raise exc

    @staticmethod
    def _ensure_newline(line: str) -> str:
        """Ensure a raw input line terminates with a newline character."""

        return line if line.endswith("\n") else f"{line}\n"


class DisconnectAwareInputSource(DummyInputSource):
    """Input source double that yields queued commands and unblocks on cooperative stop flag."""

    def __init__(
        self,
        inputs: Sequence[str] | None = None,
        *,
        stop_event: util.TaskEvent | None = None,
        timeout: float = 3.0,
        input_exception: BaseException | None = None,
    ) -> None:
        """Initialize the disconnect-aware input source double."""

        super().__init__(inputs)
        self._stop_event = stop_event
        self._timeout = timeout
        self.input_exception = input_exception

    def read_raw(self, prompt: str = "", /) -> str:
        """Return next input or wait for cooperative stop event before returning empty string."""

        self._prepare_read(prompt)

        if self._inputs:
            return self._ensure_newline(self._inputs.popleft())

        if self._stop_event is not None:
            if not self._stop_event.wait(timeout=self._timeout):
                raise TimeoutError(f"Timed out waiting {self._timeout}s for stop event.")

            return ""

        raise EOFError("No further input available and no stop event registered.")


class PacedInteractiveInputSource(DummyInputSource):
    """Input source double that paces queued commands against view output reception."""

    def __init__(
        self,
        interactions: Sequence[tuple[str, bytes]],
        view: DummyView,
        *,
        is_idle_predicate: Callable[[], bool] | None = None,
        terminal_exception: BaseException | None = None,
        timeout: float = 3.0,
    ) -> None:
        """Initialize the paced interactive input source double."""

        super().__init__()
        self._interactions: deque[tuple[str, bytes]] = deque(interactions)
        self._view = view
        self._is_idle_predicate = is_idle_predicate
        self._terminal_exception: BaseException = terminal_exception if terminal_exception is not None else KeyboardInterrupt()
        self._timeout = timeout
        self._last_expected: bytes | None = None
        self._view_cursor: int = 0

    def read_raw(self, prompt: str = "", /) -> str:
        """Pace command submission against previous response reception before yielding next command."""

        self._prepare_read(prompt)

        if self._last_expected is not None:
            self._wait_for_view_content(self._last_expected)
            self._last_expected = None

        if self._interactions:
            cmd, expected = self._interactions.popleft()
            self._last_expected = expected

            return self._ensure_newline(cmd)

        raise self._terminal_exception

    def _wait_for_view_content(self, expected: bytes) -> None:
        """Wait for expected byte sequence to appear in view binary output while connection is idle."""

        deadline = time.monotonic() + self._timeout

        while time.monotonic() < deadline:
            accumulated = b"".join(self._view.binary_data[self._view_cursor :])
            idle = self._is_idle_predicate() if self._is_idle_predicate is not None else True

            if expected in accumulated and idle:
                self._view_cursor = len(self._view.binary_data)

                return

            time.sleep(0.005)

        raise TimeoutError(f"Timed out waiting for expected view output: {expected!r}")
