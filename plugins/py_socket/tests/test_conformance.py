"""Plugin conformance test suite execution for py_socket."""

from pathlib import Path

import pytest
from declusor import testing

import declusor_py_socket as py_socket


class TestPySocketConformance(testing.PluginConformanceTestSuite[py_socket.plugin.PySocketConfig]):
    """Verify PySocketPlugin strictly complies with the IPluginExtension contract."""

    @pytest.fixture
    def plugin_class(self) -> type[py_socket.PySocketPlugin]:
        return py_socket.PySocketPlugin

    @pytest.fixture
    def sample_options(self, tmp_path: Path) -> dict[str, Path]:
        launcher = tmp_path / "py_socket_client.py"
        launcher.write_text("# py_socket test launcher")

        libraries = tmp_path / "libraries"
        libraries.mkdir(exist_ok=True)

        modules = tmp_path / "modules"
        modules.mkdir(exist_ok=True)

        return {
            "launcher_path": launcher,
            "libraries_dir": libraries,
            "modules_dir": modules,
        }
