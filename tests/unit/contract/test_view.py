"""Unit tests for the IView presentation contract and DummyView double."""

import inspect

import pytest

from declusor import contract
from declusor.testing import DummyView


class MinimalConcreteView(contract.IView):
    """Minimal concrete view delegating directly to abstract super methods."""

    def write_message(self, message: str, /) -> None:
        """Forward to abstract superclass."""

        super().write_message(message)  # type: ignore[safe-super]

    def write_error(self, message: str | BaseException, /) -> None:
        """Forward to abstract superclass."""

        super().write_error(message)  # type: ignore[safe-super]

    def write_warning(self, message: str | BaseException, /) -> None:
        """Forward to abstract superclass."""

        super().write_warning(message)  # type: ignore[safe-super]

    def write_info(self, message: str, /) -> None:
        """Forward to abstract superclass."""

        super().write_info(message)  # type: ignore[safe-super]

    def write_success(self, message: str, /) -> None:
        """Forward to abstract superclass."""

        super().write_success(message)  # type: ignore[safe-super]

    def write_binary_data(self, data: bytes, /) -> None:
        """Forward to abstract superclass."""

        super().write_binary_data(data)  # type: ignore[safe-super]

    def clear(self) -> None:
        """Forward to abstract superclass."""

        super().clear()  # type: ignore[safe-super]


class TestIViewContract:
    """Tests verifying the IView abstract base class contract."""

    def test_iview_direct_instantiation__raises_type_error(self) -> None:
        """Verify IView cannot be instantiated directly as it is an abstract base class."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IView()  # type: ignore[abstract]

    def test_iview_abstract_methods__declares_all_required_output_contracts(self) -> None:
        """Verify IView declares the expected abstract methods for output presentation."""

        expected_methods = {
            "write_message",
            "write_error",
            "write_warning",
            "write_info",
            "write_success",
            "write_binary_data",
            "clear",
        }

        assert contract.IView.__abstractmethods__ == frozenset(expected_methods)

    def test_iview_subclass_missing_methods__cannot_be_instantiated(self) -> None:
        """Verify an incomplete subclass of IView fails instantiation."""

        class IncompleteView(contract.IView):
            def write_message(self, message: str, /) -> None:
                pass

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            IncompleteView()  # type: ignore[abstract]

    def test_iview_super_calls__raise_not_implemented_error(self) -> None:
        """Verify abstract method default implementations raise NotImplementedError when called."""

        view = MinimalConcreteView()

        with pytest.raises(NotImplementedError):
            view.write_message("hello")

        with pytest.raises(NotImplementedError):
            view.write_error("error occurred")

        with pytest.raises(NotImplementedError):
            view.write_warning("warning occurred")

        with pytest.raises(NotImplementedError):
            view.write_info("informational note")

        with pytest.raises(NotImplementedError):
            view.write_success("success note")

        with pytest.raises(NotImplementedError):
            view.write_binary_data(b"\x00\x01")

        with pytest.raises(NotImplementedError):
            view.clear()

    def test_iview_method_signatures__enforce_positional_only_contract(self) -> None:
        """Verify IView method signatures define positional-only parameters."""

        methods_and_params = (
            (contract.IView.write_message, "message"),
            (contract.IView.write_error, "message"),
            (contract.IView.write_warning, "message"),
            (contract.IView.write_info, "message"),
            (contract.IView.write_success, "message"),
            (contract.IView.write_binary_data, "data"),
        )

        for func, param_name in methods_and_params:
            sig = inspect.signature(func)
            param = sig.parameters[param_name]

            assert param.kind == inspect.Parameter.POSITIONAL_ONLY


class TestDummyViewContractConformance:
    """Slim conformance checks verifying DummyView implements the IView contract."""

    def test_dummy_view__implements_iview_and_positional_only_contract(self) -> None:
        """Verify DummyView subclasses IView and rejects keyword arguments across output methods."""

        view = DummyView()

        assert issubclass(DummyView, contract.IView)
        assert isinstance(view, contract.IView)

        with pytest.raises(TypeError, match="positional-only"):
            view.write_message(message="Session initiated")  # type: ignore[call-arg]
        with pytest.raises(TypeError, match="positional-only"):
            view.write_error(message="Network timeout")  # type: ignore[call-arg]
        with pytest.raises(TypeError, match="positional-only"):
            view.write_warning(message="Heartbeat overdue")  # type: ignore[call-arg]
        with pytest.raises(TypeError, match="positional-only"):
            view.write_info(message="Catalog cache refreshed")  # type: ignore[call-arg]
        with pytest.raises(TypeError, match="positional-only"):
            view.write_success(message="Configuration applied cleanly")  # type: ignore[call-arg]
        with pytest.raises(TypeError, match="positional-only"):
            view.write_binary_data(data=b"\x00\x01\x02")  # type: ignore[call-arg]
