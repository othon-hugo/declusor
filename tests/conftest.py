"""Pytest configuration and fixture registrations for Declusor test suites."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest

from declusor.testing import doubles

TESTS_DATA_DIR = Path(__file__).parent / "data"


@pytest.fixture
def tests_data_dir() -> Path:
    """Return the root directory containing static test data and fixtures."""

    return TESTS_DATA_DIR


@pytest.fixture(scope="session", autouse=True)
def normalize_posix_umask() -> Generator[None, None, None]:
    """Ensure test directories created via mkdir() are not world-writable in umask-0000 containers."""

    if os.name != "posix":
        yield
        return

    previous_umask = os.umask(0o022)

    if (previous_umask & 0o002) != 0:
        os.umask(previous_umask)
        yield
        return

    try:
        yield
    finally:
        os.umask(previous_umask)


@pytest.fixture(autouse=True)
def reset_test_doubles() -> Generator[None, None, None]:
    """Ensure static test double state is cleanly reset before and after every test."""

    doubles.DummyImplant.reset()
    doubles.DummyTransportExtension.reset()
    yield
    doubles.DummyImplant.reset()
    doubles.DummyTransportExtension.reset()
