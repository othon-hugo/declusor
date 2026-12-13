"""Unit tests for IOperationRenderer contract in declusor.contract.renderer."""

import pytest

from declusor import config, contract


class TestIOperationRendererContract:
    """Tests verifying abstract contract enforcement on IOperationRenderer."""

    def test_ioperation_renderer__direct_instantiation__raises_type_error(self) -> None:
        """IOperationRenderer cannot be instantiated directly."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IOperationRenderer()  # type: ignore[abstract]

    def test_ioperation_renderer__concrete_subclass__renders_operation(self) -> None:
        """A concrete subclass implementing render_operation_command satisfies IOperationRenderer."""

        class StubRenderer(contract.IOperationRenderer):
            """Minimal concrete IOperationRenderer implementation."""

            def render_operation_command(self, opcode: config.OperationCode, /, *args: object) -> str | None:
                """Return opcode value joined with arguments."""

                return " ".join((opcode.value, *(str(arg) for arg in args)))

        renderer = StubRenderer()
        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, "id") == "EXECUTE_COMMAND id"
