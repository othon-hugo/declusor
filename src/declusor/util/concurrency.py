"""Thread-based cooperative concurrency, task pools, and synchronization primitives."""

import time
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass
from enum import Enum
from threading import Event, Lock, Thread
from types import TracebackType
from typing import Literal, Self

from declusor import config

__all__ = [
    "Task",
    "TaskEvent",
    "TaskHandler",
    "TaskLock",
    "TaskPool",
    "TaskPoolState",
]

type TaskHandler = Callable[["TaskEvent"], object]
"""Callable invoked by each worker thread with the shared stop-event."""


class TaskPoolState(Enum):
    """Explicit lifecycle states for ``TaskPool``."""

    CREATED = "created"
    """Tasks may be registered; no threads have been started yet."""

    RUNNING = "running"
    """Registered worker threads have been started."""

    STOPPED = "stopped"
    """Stop signal issued and threads drained."""


class TaskEvent(Event):
    """A ``threading.Event`` used as a cooperative stop-flag for ``TaskPool`` tasks."""


class TaskLock:
    """A mutual exclusion primitive wrapping a thread lock for task synchronization."""

    def __init__(self) -> None:
        """Initialize an underlying mutual exclusion lock."""

        self._lock = Lock()

    def acquire(self, blocking: bool = True, timeout: float = -1.0) -> bool:
        """Acquire the lock, blocking or non-blocking."""

        return self._lock.acquire(blocking, timeout)

    def release(self) -> None:
        """Release the lock."""

        self._lock.release()

    def locked(self) -> bool:
        """Return True if the lock is currently acquired."""

        return self._lock.locked()

    def __enter__(self) -> bool:
        """Enter context manager and acquire lock."""

        return self._lock.acquire()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Exit context manager and release lock."""

        self._lock.release()


@dataclass
class Task:
    """Holds the outcome of a single task execution (result or exception)."""

    result: object | None = None
    """Returned result of the task callable upon successful completion."""

    exception: Exception | None = None
    """Captured exception raised during task callable execution."""


class TaskPool:
    """Manages a bounded pool of threads with cooperative cancellation.

    Tasks are registered via ``add_task``, started with ``start_all``, and
    cancelled by setting the shared ``TaskEvent`` (via ``stop``). Results and
    exceptions are collected in ``Task`` objects accessible through ``errors``
    and ``return_all``.

    Supports the context manager protocol: starts all tasks on enter, drains
    and raises any worker exceptions on exit without masking body exceptions.
    """

    def __init__(
        self,
        stop_event: TaskEvent | None = None,
        max_size: int = config.DEFAULT_TASK_POOL_MAX_SIZE,
        daemon_mode: bool = True,
    ) -> None:
        """Initialize a task pool.

        Args:
            stop_event: Optional shared cooperative stop event. A new event is
                created when omitted.
            max_size: Positive maximum number of tasks that may be registered.
            daemon_mode: Whether worker threads are daemon threads. Defaults to True.

        Raises:
            ValueError: If ``max_size`` is not positive.
        """

        if isinstance(max_size, bool) or not isinstance(max_size, int):
            raise TypeError(f"max_size must be an integer, got {type(max_size).__name__}.")

        if max_size <= 0:
            raise ValueError(f"max_size must be positive, got {max_size}.")

        self._owns_stop_event = stop_event is None
        self._stop_event = stop_event if stop_event is not None else TaskEvent()
        self._daemon_mode = daemon_mode
        self._max_size = max_size
        self._state = TaskPoolState.CREATED

        self._lock = Lock()
        self._threads: dict[Thread, Task] = {}
        self._started_threads: set[Thread] = set()
        self._results: list[Task] = []

    @property
    def state(self) -> TaskPoolState:
        """Return the current lifecycle state of the pool."""

        with self._lock:
            return self._state

    @property
    def errors(self) -> list[Exception]:
        """Return exceptions from all completed tasks."""

        with self._lock:
            return [r.exception for r in self._results if r.exception is not None]

    @property
    def is_running(self) -> bool:
        """Return True if any registered worker thread is currently alive."""

        with self._lock:
            threads = tuple(self._threads)

        return any(thread.is_alive() for thread in threads)

    def add_task(self, handle_task: TaskHandler, /, name: str | None = None) -> None:
        """Register a task without starting it.

        Args:
            handle_task: Callable that accepts a ``TaskEvent`` stop-flag.
            name: Optional name for the underlying thread (aids debugging).

        Raises:
            RuntimeError: If the pool is already at ``max_size`` threads.
        """

        with self._lock:
            if len(self._threads) >= self._max_size:
                raise RuntimeError("Maximum number of threads reached")

            thread_task = Task()
            thread = Thread(target=self._run_task, args=(handle_task, thread_task), daemon=self._daemon_mode, name=name)
            self._threads[thread] = thread_task

    def start_all(self) -> None:
        """Start all registered threads that have not yet been started."""

        with self._lock:
            if self._owns_stop_event:
                self._stop_event.clear()

            pending = [thread for thread in self._threads if thread not in self._started_threads]

            for thread in pending:
                self._started_threads.add(thread)

            if pending:
                self._state = TaskPoolState.RUNNING

        for thread in pending:
            thread.start()

    def wait_all(self, timeout: float | None = None) -> None:
        """Wait until all started threads have finished execution.

        Args:
            timeout: Optional maximum seconds shared across all remaining joins.
                If None, waits indefinitely.
        """

        deadline = time.monotonic() + timeout if timeout is not None else None

        with self._lock:
            threads = tuple(self._started_threads)

        for thread in threads:
            if not thread.is_alive():
                continue

            if deadline is None:
                thread.join()
                continue

            remaining = max(0.0, deadline - time.monotonic())
            thread.join(timeout=remaining)

    def stop(self) -> None:
        """Signal all threads to stop (cooperative cancellation)."""

        self._stop_event.set()

    def return_all(self, timeout: float = config.DEFAULT_TASK_WAIT_TIMEOUT_SECONDS, /) -> Generator[Task, None, None]:
        """Stop all threads, eagerly join them against a shared deadline, and yield results.

        Sets the stop-event, waits up to *timeout* seconds total across all
        started threads, and records a ``TimeoutError`` for any thread that
        does not exit in time. All joins complete before the first result is
        yielded so abandoning the generator cannot leak unjoined threads.

        Args:
            timeout: Total seconds budget shared across all joins.

        Yields:
            One ``Task`` per registered thread, in registration order.
        """

        self._stop_event.set()
        deadline = time.monotonic() + max(0.0, timeout)

        with self._lock:
            entries = tuple(self._threads.items())
            started = set(self._started_threads)

        for thread, _task in entries:
            if thread in started and thread.is_alive():
                remaining = max(0.0, deadline - time.monotonic())
                thread.join(timeout=remaining)

        collected: list[Task] = []

        with self._lock:
            for thread, task in entries:
                if thread in started and thread.is_alive():
                    task.exception = TimeoutError(f"Thread {thread.name or thread.native_id!r} did not exit in time")

                self._threads.pop(thread, None)
                self._started_threads.discard(thread)
                self._results.append(task)
                collected.append(task)

            self._state = TaskPoolState.STOPPED

        yield from collected

    def __enter__(self) -> Self:
        """Start all registered tasks on context entry."""

        with self._lock:
            self._results.clear()

        self.start_all()

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> Literal[False]:
        """Stop worker tasks and aggregate raised exceptions on context exit.

        Never masks an exception raised inside the ``with`` block itself.
        """

        self._drain_all()

        if exc_val is None and (errors := self.errors):
            raise ExceptionGroup("One or more exceptions occurred during thread execution.", errors)

        return False

    def __iter__(self) -> Iterator[Task]:
        """Iterate over remaining tasks."""

        with self._lock:
            return iter(tuple(self._threads.values()))

    def _drain_all(self, timeout: float = config.DEFAULT_TASK_WAIT_TIMEOUT_SECONDS) -> None:
        """Consume all remaining tasks and record their outcomes."""

        for _ in self.return_all(timeout):
            pass

    def _run_task(self, handle_task: TaskHandler, /, thread_result: Task) -> None:
        """Execute a task callable and store its returned value or raised exception."""

        try:
            result = handle_task(self._stop_event)
        except Exception as error:
            with self._lock:
                thread_result.exception = error
        else:
            with self._lock:
                thread_result.result = result
