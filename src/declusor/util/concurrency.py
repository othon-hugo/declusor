"""Thread-based cooperative concurrency, task pools, and synchronization primitives."""

from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass
from threading import Event, Lock, Thread
from types import TracebackType
from typing import Literal, Self

from declusor import config

type TaskHandler = Callable[["TaskEvent"], object]
"""Callable invoked by each worker thread with the shared stop-event."""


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
    """Manages a bounded pool of daemon threads with cooperative cancellation.

    Tasks are registered via ``add_task``, started with ``start_all``, and
    cancelled by setting the shared ``TaskEvent`` (via ``stop``). Results and
    exceptions are collected in ``Task`` objects accessible through ``errors``
    and ``return_all``.

    Supports the context manager protocol: starts all tasks on enter, drains
    and raises any exceptions on exit.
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

        if max_size <= 0:
            raise ValueError(f"max_size must be positive, got {max_size}.")

        self._stop_event = stop_event if stop_event is not None else TaskEvent()
        self._daemon_mode = daemon_mode
        self._max_size = max_size

        self._threads: dict[Thread, Task] = {}
        self._started_threads: set[Thread] = set()
        self._results: list[Task] = []

    @property
    def errors(self) -> list[Exception]:
        """Return exceptions from all completed tasks."""

        return [r.exception for r in self._results if r.exception is not None]

    @property
    def is_running(self) -> bool:
        """Return True if any registered worker thread is currently alive."""

        return any(thread.is_alive() for thread in self._threads)

    def add_task(self, handle_task: TaskHandler, /, name: str | None = None) -> None:
        """Register a task without starting it.

        Args:
            handle_task: Callable that accepts a ``TaskEvent`` stop-flag.
            name: Optional name for the underlying thread (aids debugging).

        Raises:
            RuntimeError: If the pool is already at ``max_size`` threads.
        """

        if len(self._threads) >= self._max_size:
            raise RuntimeError("Maximum number of threads reached")

        thread_task = Task()
        thread = Thread(target=self._run_task, args=(handle_task, thread_task), daemon=self._daemon_mode, name=name)

        self._threads[thread] = thread_task

    def start_all(self) -> None:
        """Start all registered threads that have not yet been started."""

        self._stop_event.clear()

        for thread in self._threads:
            if thread not in self._started_threads:
                self._started_threads.add(thread)
                thread.start()

    def wait_all(self, timeout: float | None = None) -> None:
        """Wait until all threads have finished execution.

        Args:
            timeout: Optional maximum seconds to wait for each thread to join.
                If None, waits indefinitely.
        """

        for thread in list(self._threads):
            if thread.is_alive():
                thread.join(timeout=timeout)

    def stop(self) -> None:
        """Signal all threads to stop (cooperative cancellation)."""

        self._stop_event.set()

    def return_all(self, timeout: float = config.DEFAULT_TASK_WAIT_TIMEOUT_SECONDS, /) -> Generator[Task, None, None]:
        """Stop all threads, join them, and yield their ``Task`` results one by one.

        Sets the stop-event, waits up to *timeout* seconds per thread, and
        records a ``TimeoutError`` for any thread that does not exit in time.

        Args:
            timeout: Seconds to wait for each thread to finish.

        Yields:
            One ``Task`` per registered thread, in registration order.
        """

        self._stop_event.set()

        for thread, task in tuple(self._threads.items()):
            if thread.is_alive():
                thread.join(timeout=timeout)

            if thread.is_alive():
                task.exception = TimeoutError(f"Thread {thread.name or thread.native_id!r} did not exit in time")

            self._threads.pop(thread)
            self._started_threads.discard(thread)
            self._results.append(task)

            yield task

    def _drain_all(self, timeout: float = config.DEFAULT_TASK_WAIT_TIMEOUT_SECONDS) -> None:
        """Consume all remaining tasks and record their outcomes."""

        for _ in self.return_all(timeout):
            pass

    def _run_task(self, handle_task: TaskHandler, /, thread_result: Task) -> None:
        """Execute a task callable and store its returned value or raised exception."""

        try:
            thread_result.result = handle_task(self._stop_event)
        except Exception as e:
            thread_result.exception = e

    def __enter__(self) -> Self:
        """Start all registered tasks on context entry."""

        self.start_all()

        return self

    def __exit__(
        self,
        exc_t: type[BaseException] | None,
        exc_v: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> Literal[False]:
        """Stop worker tasks and aggregate raised exceptions on context exit."""

        self._drain_all()

        if errors := self.errors:
            raise ExceptionGroup("One or more exceptions occurred during thread execution.", errors) from exc_v

        return False

    def __iter__(self) -> Iterator[Task]:
        """Iterate over remaining tasks."""

        return iter(tuple(self._threads.values()))
