"""Unit tests for the generic IEntryPoint protocol."""

from declusor import contract, testing


class TestEntryPointProtocol:
    """Verify IEntryPoint structural contract behavior."""

    def test_entry_point__structural_implementation__exposes_name_and_load(self) -> None:
        """A structural implementation satisfies IEntryPoint[T] and returns its loaded object."""

        ep: contract.IEntryPoint[int] = testing.DummyEntryPoint(name="sample", target=42)

        assert ep.name == "sample"
        assert ep.load() == 42
