"""Unit tests for the generic IEntryPoint protocol."""

from dataclasses import dataclass

from declusor import contract


@dataclass(frozen=True)
class _SampleEntryPoint:
    """Minimal implementation satisfying IEntryPoint[int]."""

    name: str
    value: int

    def load(self) -> int:
        return self.value


class TestEntryPointProtocol:
    """Verify IEntryPoint structural contract behavior."""

    def test_entry_point__structural_implementation__exposes_name_and_load(self) -> None:
        """A structural implementation satisfies IEntryPoint[T] and returns its loaded object."""

        ep: contract.IEntryPoint[int] = _SampleEntryPoint(name="sample", value=42)

        assert ep.name == "sample"
        assert ep.load() == 42
