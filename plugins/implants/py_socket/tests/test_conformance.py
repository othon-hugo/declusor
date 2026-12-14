"""Implant conformance test suite execution for py_socket."""

import pytest
from declusor import testing

import declusor_py_socket as py_socket


class TestPySocketConformance(testing.ImplantConformanceTestSuite[py_socket.PySocketConfig]):
    """Verify PySocketImplant strictly complies with the IImplantExtension contract."""

    @pytest.fixture
    def implant_class(self) -> type[py_socket.PySocketImplant]:
        """Provide the PySocketImplant class under test."""

        return py_socket.PySocketImplant
