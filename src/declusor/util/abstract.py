"""Shared structural protocols for stateless utility primitives."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class BinaryWriter(Protocol):
    """Structural protocol for binary stream writers."""

    def write_binary_data(self, data: bytes, /) -> None:
        """Write raw binary payload.

        Args:
            data: Binary payload to write verbatim.
        """

        ...
