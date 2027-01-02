"""Unit tests verifying ShellSocketProcessor asset resolution, libraries, and modules."""

import re
import subprocess
from pathlib import Path

import pytest
from declusor import config, contract

import declusor_shell_socket as shell_socket


class TestShellSocketProcessor:
    """Tests for ShellSocketProcessor asset loading, traversal prevention, and stager rendering."""

    def test_load_all_libraries__valid_directory__returns_mapping(self, tmp_path: Path) -> None:
        """Verify load_all_libraries loads all valid shell library scripts into a mapping."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "common.sh").write_bytes(b"echo common")
        (libraries / "network.sh").write_bytes(b"echo network")
        (libraries / "ignored.txt").write_bytes(b"ignored")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        loaded = processor.load_all_libraries()

        assert loaded == {
            "common.sh": b"echo common",
            "network.sh": b"echo network",
        }

    def test_load_all_libraries__missing_directory__returns_empty_mapping(self, tmp_path: Path) -> None:
        """Verify load_all_libraries returns empty dictionary when libraries directory does not exist."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        assert processor.load_all_libraries() == {}

    def test_load_library__valid_name__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_library loads a specific library by name."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "default.sh").write_bytes(b"echo default")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        assert processor.load_library("default.sh") == b"echo default"

    def test_load_library__relative_path_traversal__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_library rejects relative dot-dot path traversal attempts."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (tmp_path / "secret.sh").write_bytes(b"secret")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes library directory"):
            processor.load_library("../secret.sh")

    def test_load_library__absolute_path_traversal__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_library rejects absolute path outside the permitted libraries directory."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        secret_file = tmp_path / "secret.sh"
        secret_file.write_bytes(b"secret")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes library directory"):
            processor.load_library(str(secret_file))

    def test_libraries__concatenates_all_libraries(self, tmp_path: Path) -> None:
        """Verify libraries property concatenates all standard library scripts."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "a.sh").write_bytes(b"echo a")
        (libraries / "b.sh").write_bytes(b"echo b")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        assert processor.libraries == b"echo a\necho b"

    def test_load_module__valid_name__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_module reads modules from the designated modules directory."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        (modules / "info.sh").write_bytes(b"echo info")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        assert processor.load_module("info.sh") == b"echo info"

    def test_load_module__relative_and_absolute_traversal__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_module rejects relative and absolute path traversal escapes."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        outside_file = tmp_path / "outside.sh"
        outside_file.write_bytes(b"outside")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module("../outside.sh")

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module(str(outside_file))

    def test_load_module__unauthorized_extension__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_module rejects unauthorized file extensions."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        (modules / "outside.txt").write_bytes(b"outside")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="Unsupported module file extension"):
            processor.load_module("outside.txt")

    def test_render_launcher__valid_parameters__substitutes_template_variables(self, tmp_path: Path) -> None:
        """Verify render_launcher formats launcher script template with host and port."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        launcher = launchers / "shell_socket_client.sh"
        launcher.write_text("connect $DECLUSOR_HOST $DECLUSOR_PORT", encoding="utf-8")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000)
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert decoded == "connect 127.0.0.1 9000"

    def test_render_launcher__staged_kind__substitutes_stager_template(self, tmp_path: Path) -> None:
        """Verify render_launcher formats stager script template with host and port."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        stager = launchers / "shell_socket_stager.sh"
        stager.write_text("connect $DECLUSOR_HOST $DECLUSOR_PORT", encoding="utf-8")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000, kind=config.LauncherKind.STAGED)

        assert rendered == b"connect 127.0.0.1 9000"

    def test_find_module__with_extension_and_without_extension__finds_target_module(self, tmp_path: Path) -> None:
        """find_module resolves target module path both with and without .sh extension."""

        modules = tmp_path / "modules" / "discovery"
        modules.mkdir(parents=True)
        mod_file = modules / "sysinfo.sh"
        mod_file.write_bytes(b"# sysinfo")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        assert processor.find_module("discovery/sysinfo") == mod_file
        assert processor.find_module("discovery/sysinfo.sh") == mod_file

    def test_find_module__with_modules_prefix__normalizes_and_finds_module(self, tmp_path: Path) -> None:
        """find_module strips leading modules/ prefix to support autocompleted asset paths."""

        modules = tmp_path / "modules" / "discovery"
        modules.mkdir(parents=True)
        mod_file = modules / "sysinfo.sh"
        mod_file.write_bytes(b"# sysinfo")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = shell_socket.ShellSocketProcessor(fs)

        assert processor.find_module("modules/discovery/sysinfo") == mod_file
        assert processor.find_module("modules/discovery/sysinfo.sh") == mod_file

    def test_assets__bash32_compatibility_and_syntax_check(self) -> None:
        """Verify all shell_socket assets parse under bash -n and avoid Bash 4+/5+ only syntax."""

        assets_root = Path(__file__).parent.parent / "src" / "declusor_shell_socket" / "assets"
        shell_files = sorted(assets_root.rglob("*.sh"))
        assert len(shell_files) >= 19

        bash4_patterns = (
            (re.compile(r"(?:^|[;\s])declare\s+-[a-zA-Z]*A"), "declare -A associative array (Bash 4.0+)"),
            (re.compile(r"(?:^|[;\s])local\s+-[a-zA-Z]*n"), "local -n nameref (Bash 4.3+)"),
            (re.compile(r"(?:^|[;\s])(?:mapfile|readarray)\b"), "mapfile/readarray builtin (Bash 4.0+)"),
            (re.compile(r"\|\&"), "|& pipe stderr shorthand (Bash 4.0+)"),
            (re.compile(r"\&>>"), "&>> append redirect shorthand (Bash 4.0+)"),
            (re.compile(r"\$\{[a-zA-Z_][a-zA-Z0-9_]*(?:,,|\^\^)\}"), "case modification expansion (Bash 4.0+)"),
        )

        for script in shell_files:
            proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
            assert proc.returncode == 0, f"bash -n failed for {script}: {proc.stderr}"

            for lineno, raw_line in enumerate(script.read_text(encoding="utf-8").splitlines(), start=1):
                stripped = raw_line.lstrip()
                if stripped.startswith("#"):
                    continue
                for pattern, label in bash4_patterns:
                    assert pattern.search(raw_line) is None, f"Forbidden {label} at {script}:{lineno}: {raw_line!r}"

    def test_render_launcher__symlink_escaping_launchers_dir__raises_launcher_delivery_error(self, tmp_path: Path) -> None:
        """Both STAGED and STAGELESS launcher rendering reject symlinks escaping launchers/."""

        outside = tmp_path / "outside_secret.txt"
        outside.write_text("secret", encoding="utf-8")

        assets_root = tmp_path / "assets"
        assets_root.mkdir()
        launchers = assets_root / "launchers"
        launchers.mkdir()
        (launchers / "shell_socket_client.sh").symlink_to(outside)
        (launchers / "shell_socket_stager.sh").symlink_to(outside)

        fs = contract.ImplantFilesystem.from_root(assets_root)
        processor = shell_socket.ShellSocketProcessor(fs)

        with pytest.raises(config.LauncherDeliveryError):
            processor.render_launcher("127.0.0.1", 9000, kind=config.LauncherKind.STAGELESS)

        with pytest.raises(config.LauncherDeliveryError):
            processor.render_launcher("127.0.0.1", 9000, kind=config.LauncherKind.STAGED)
