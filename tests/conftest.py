"""Pytest configuration and fixture registrations for Declusor test suites."""

from collections.abc import Generator
from pathlib import Path

import pytest

from declusor.testing import doubles

pytest_plugins = ["declusor.testing.pytest_plugin"]

TESTS_DATA_DIR = Path(__file__).parent / "data"


@pytest.fixture
def tests_data_dir() -> Path:
    """Return the root directory containing static test data and fixtures."""

    return TESTS_DATA_DIR


@pytest.fixture(autouse=True)
def reset_test_doubles() -> Generator[None, None, None]:
    """Ensure static test double state is cleanly reset before and after every test."""

    doubles.DummyImplant.reset()
    doubles.DummyTransportExtension.reset()
    yield
    doubles.DummyImplant.reset()
    doubles.DummyTransportExtension.reset()
