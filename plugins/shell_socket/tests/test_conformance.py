"""Plugin conformance test suite execution for shell_socket."""

from pathlib import Path

import pytest
from declusor import testing

import declusor_shell_socket as shell_socket


class TestShellSocketConformance(testing.PluginConformanceTestSuite[shell_socket.plugin.ShellSocketConfig]):
    """Verify ShellSocketPlugin strictly complies with the IPluginExtension contract."""

    @pytest.fixture
    def plugin_class(self) -> type[shell_socket.ShellSocketPlugin]:
        return shell_socket.ShellSocketPlugin

    @pytest.fixture
    def sample_options(self, tmp_path: Path) -> dict[str, Path]:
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
