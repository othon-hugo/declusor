"""Implant conformance test suite execution for shell_socket."""

from pathlib import Path

import pytest
from declusor import testing

import declusor_shell_socket as shell_socket


class TestShellSocketConformance(testing.ImplantConformanceTestSuite[shell_socket.ShellSocketConfig]):
    """Verify ShellSocketImplant strictly complies with the IImplantExtension contract."""

    @pytest.fixture
    def implant_class(self) -> type[shell_socket.ShellSocketImplant]:
        """Provide the ShellSocketImplant class under test."""

        return shell_socket.ShellSocketImplant

    @pytest.fixture
    def sample_options(self, tmp_path: Path) -> dict[str, Path]:
        """Provide sample options mapping for conformance validation."""

        launcher = tmp_path / "client.sh"
        launcher.write_text("test")

        libraries = tmp_path / "libraries"
        libraries.mkdir(exist_ok=True)

        modules = tmp_path / "modules"
        modules.mkdir(exist_ok=True)

        return {
            "launcher_path": launcher,
            "libraries_dir": libraries,
            "modules_dir": modules,
        }
