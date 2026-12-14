"""Unit tests for ConnectorTemplateStore SSOT discovery and rendering."""

from pathlib import Path

import pytest

from declusor import config, core


class TestConnectorTemplateStore:
    """Verify template discovery, runtime derivation, and fail-fast rendering."""

    def test_init__discovers_templates_and_derives_supported_runtimes(self, tmp_path: Path) -> None:
        """Discover *_connector.*.tmpl files and derive supported_runtimes automatically."""

        (tmp_path / "python_connector.py.tmpl").write_text("connect({host}, {port})\n", encoding="utf-8")
        (tmp_path / "posix_sh_connector.sh.tmpl").write_text("exec 3<>/dev/tcp/{host}/{port}\n", encoding="utf-8")
        (tmp_path / "README.md").write_text("ignored", encoding="utf-8")

        store = core.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")

        assert store.supported_runtimes == frozenset({"python", "posix_sh"})
        assert store.supports(config.TargetRuntime.PYTHON) is True
        assert store.supports("posix_sh") is True
        assert store.supports("powershell") is False

    def test_render__supported_runtime__interpolates_and_strips_template(self, tmp_path: Path) -> None:
        """Render template using TargetRuntime enum or string identifier."""

        (tmp_path / "python_connector.py.tmpl").write_text("host={host}, port={port}\n", encoding="utf-8")
        store = core.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")

        rendered = store.render(config.TargetRuntime.PYTHON, host="127.0.0.1", port=4444)
        assert rendered == "host=127.0.0.1, port=4444"

    def test_render__unsupported_runtime__raises_transport_error(self, tmp_path: Path) -> None:
        """Raise TransportError naming the transport and supported runtimes."""

        (tmp_path / "python_connector.py.tmpl").write_text("ok", encoding="utf-8")
        store = core.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")

        with pytest.raises(config.TransportError, match="does not support target runtime 'posix_sh'"):
            store.render(config.TargetRuntime.POSIX_SH)

    def test_init__empty_or_duplicate_templates__raises_value_error(self, tmp_path: Path) -> None:
        """Fail fast when no templates exist or duplicate templates map to the same runtime."""

        with pytest.raises(ValueError, match="no '\\*_connector\\.\\*\\.tmpl' files found"):
            core.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")

        (tmp_path / "python_connector.py.tmpl").write_text("a", encoding="utf-8")
        (tmp_path / "python_connector.txt.tmpl").write_text("b", encoding="utf-8")

        with pytest.raises(ValueError, match="Duplicate connector template for target runtime 'python'"):
            core.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")
