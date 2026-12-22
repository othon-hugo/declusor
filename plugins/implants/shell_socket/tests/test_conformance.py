"""Implant conformance test suite execution for shell_socket."""

import pytest
from declusor import testing

import declusor_shell_socket as shell_socket


class TestShellSocketConformance(testing.ImplantConformanceTestSuite[shell_socket.ShellSocketConfig]):
    """Verify ShellSocketImplant strictly complies with the IImplantExtension contract."""

    @pytest.fixture
    def implant_class(self) -> type[shell_socket.ShellSocketImplant]:
        """Provide the ShellSocketImplant class under test."""

        return shell_socket.ShellSocketImplant
