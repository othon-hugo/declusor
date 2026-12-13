"""Shared fixtures and pytest marker hooks for core E2E tests."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Apply the 'e2e' marker automatically to all tests under tests/e2e/."""

    e2e_dir = Path(__file__).parent.resolve()

    for item in items:
        if e2e_dir in Path(item.fspath).resolve().parents:
            item.add_marker(pytest.mark.e2e)


class CliSubprocessRunner(Protocol):
    """Callable protocol for invoking ``python -m declusor`` in a subprocess."""

    def __call__(self, args: Sequence[str], *, timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
        """Execute ``python -m declusor`` with ``args`` and return the completed process."""

        ...


@pytest.fixture
def run_cli_subprocess() -> CliSubprocessRunner:
    """Execute ``python -m declusor`` in an isolated subprocess with bounded timeout."""

    def _runner(
        args: Sequence[str],
        *,
        timeout: float = 10.0,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "declusor", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    return _runner
