"""Generic Python package entry point protocol for dynamic extension discovery."""

from typing import Protocol


class IEntryPoint[T](Protocol):
    """Protocol representing a discoverable Python package entry point."""

    @property
    def name(self) -> str:
        """Entry point identifier."""

        ...

    def load(self) -> T:
        """Load and return the registered extension class."""

        ...
