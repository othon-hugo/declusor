"""Unit tests for ConnectorTemplateStore in declusor.sdk.transport."""

from pathlib import Path

import pytest

from declusor import config, sdk


class TestConnectorTemplateStore:
    """Verify lazy template discovery, placeholder styles, and error handling."""

    def test_init__discovers_templates_lazily_and_derives_supported_runtimes(self, tmp_path: Path) -> None:
        """Discover *_connector.*.tmpl files and derive supported_runtimes automatically."""

        (tmp_path / "python_connector.py.tmpl").write_text("connect({host}, {port})\n", encoding="utf-8")
        (tmp_path / "bash_connector.sh.tmpl").write_text("exec 3<>/dev/tcp/{host}/{port}\n", encoding="utf-8")
        (tmp_path / "README.md").write_text("ignored", encoding="utf-8")

        store = sdk.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")

        assert store.supported_runtimes == frozenset({"python", "bash"})
        assert store.supports(config.TargetRuntime.PYTHON) is True
        assert store.supports(config.TargetRuntime.BASH) is True
        assert store.supports("powershell") is False

    def test_init__missing_or_empty_dir__does_not_fail_at_import_time(self, tmp_path: Path) -> None:
        """Lazy discovery avoids failing at construction when templates_dir is empty or absent."""

        store = sdk.ConnectorTemplateStore("test_pkg", tmp_path / "missing", transport_name="demo")

        assert store.supported_runtimes == frozenset()

        with pytest.raises(config.TransportError, match="does not support target runtime"):
            store.render(config.TargetRuntime.PYTHON, host="127.0.0.1", port=4444)

    def test_render__supported_runtime_brace_and_dollar_styles(self, tmp_path: Path) -> None:
        """Support both brace (.format) and dollar (string.Template) placeholder styles."""

        (tmp_path / "python_connector.py.tmpl").write_text("host={host}, port={port}\n", encoding="utf-8")
        brace_store = sdk.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")
        assert brace_store.render(config.TargetRuntime.PYTHON, host="127.0.0.1", port=4444) == "host=127.0.0.1, port=4444"

        dollar_dir = tmp_path / "dollar"
        dollar_dir.mkdir()
        (dollar_dir / "python_connector.py.tmpl").write_text("d = {'h': $host, 'p': ${port}}\n", encoding="utf-8")
        dollar_store = sdk.ConnectorTemplateStore("test_pkg", dollar_dir, transport_name="demo", placeholder_style="dollar")
        assert dollar_store.render(config.TargetRuntime.PYTHON, host="'127.0.0.1'", port=4444) == "d = {'h': '127.0.0.1', 'p': 4444}"

    def test_discover__duplicate_templates__raises_transport_validation_error(self, tmp_path: Path) -> None:
        """Fail cleanly with TransportValidationError when duplicate templates map to the same runtime."""

        (tmp_path / "python_connector.py.tmpl").write_text("a", encoding="utf-8")
        (tmp_path / "python_connector.txt.tmpl").write_text("b", encoding="utf-8")

        store = sdk.ConnectorTemplateStore("test_pkg", tmp_path, transport_name="demo")

        with pytest.raises(config.TransportValidationError, match="Duplicate connector template for target runtime 'python'"):
            _ = store.supported_runtimes
