"""Unit tests for the IInputSource contract and DummyInputSource double."""

import inspect
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from declusor import config, contract, testing


class MinimalConcreteInputSource(contract.IInputSource):
    """Minimal concrete input source delegating directly to abstract super methods."""

    def read_command(self, prompt: str = "", /) -> str:
        """Forward to abstract superclass."""

        return super().read_command(prompt)  # type: ignore[safe-super]

    def read_raw(self, prompt: str = "", /) -> str:
        """Forward to abstract superclass."""

        return super().read_raw(prompt)  # type: ignore[safe-super]

    def setup_completer(
        self,
        command_routes: Sequence[str],
        assets_dir: Path | None = None,
        route_completions: Mapping[str, tuple[config.RouteCompletionMode, ...]] | None = None,
        modules_dir: Path | None = None,
        /,
    ) -> None:
        """Forward to abstract superclass."""

        super().setup_completer(command_routes, assets_dir, route_completions, modules_dir)  # type: ignore[safe-super]


class TestIInputSourceContract:
    """Tests verifying the IInputSource abstract base class contract."""

    def test_iinput_source_direct_instantiation__raises_type_error(self) -> None:
        """Verify IInputSource cannot be instantiated directly as it is an abstract base class."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IInputSource()  # type: ignore[abstract]

    def test_iinput_source_abstract_methods__declares_all_required_input_contracts(self) -> None:
        """Verify IInputSource declares the expected abstract methods for reading operator input."""

        expected_methods = {"read_command", "read_raw", "setup_completer"}

        assert contract.IInputSource.__abstractmethods__ == frozenset(expected_methods)

    def test_iinput_source_subclass_missing_methods__cannot_be_instantiated(self) -> None:
        """Verify an incomplete subclass of IInputSource fails instantiation."""

        class IncompleteInputSource(contract.IInputSource):
            def read_command(self, prompt: str = "", /) -> str:
                return "cmd"

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            IncompleteInputSource()  # type: ignore[abstract]

    def test_iinput_source_super_calls__raise_not_implemented_error(self) -> None:
        """Verify abstract method default implementations raise NotImplementedError when called."""

        source = MinimalConcreteInputSource()

        with pytest.raises(NotImplementedError):
            source.read_command()

        with pytest.raises(NotImplementedError):
            source.read_raw()

        with pytest.raises(NotImplementedError):
            source.setup_completer(("help",))

    def test_iinput_source_method_signatures__enforce_positional_only_contract(self) -> None:
        """Verify IInputSource method signatures define positional-only parameters with empty default."""

        for func in (contract.IInputSource.read_command, contract.IInputSource.read_raw):
            sig = inspect.signature(func)
            param = sig.parameters["prompt"]

            assert param.kind == inspect.Parameter.POSITIONAL_ONLY
            assert param.default == ""

        completer_sig = inspect.signature(contract.IInputSource.setup_completer)
        for param_name in ("command_routes", "assets_dir", "route_completions", "modules_dir"):
            assert completer_sig.parameters[param_name].kind is inspect.Parameter.POSITIONAL_ONLY


class TestDummyInputSourceContractConformance:
    """Slim conformance checks verifying DummyInputSource implements IInputSource."""

    def test_dummy_input_source__implements_iinput_source_and_positional_only_contract(self) -> None:
        """Verify DummyInputSource subclasses IInputSource and rejects keyword arguments."""

        source = testing.DummyInputSource(["exit"])

        assert issubclass(testing.DummyInputSource, contract.IInputSource)
        assert isinstance(source, contract.IInputSource)

        with pytest.raises(TypeError, match="positional-only"):
            source.read_command(prompt="declusor> ")  # type: ignore[call-arg]
        with pytest.raises(TypeError, match="positional-only"):
            source.read_raw(prompt="enter> ")  # type: ignore[call-arg]
