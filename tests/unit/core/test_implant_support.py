"""Unit tests for shared implant support bases in declusor.core.implant_support."""

from pathlib import Path

import pytest

from declusor import config, contract, core, testing, util


class _SampleAssetProcessor(core.AssetProcessor):
    """Concrete AssetProcessor subclass for testing shared asset resolution and loading."""

    def render_launcher(
        self,
        host: str,
        port: int,
        /,
        *,
        acknowledge: bytes = b"",
        kind: config.LauncherKind = config.LauncherKind.STAGELESS,
        client_connector: str = "",
    ) -> bytes:
        """Return deterministic launcher bytes for testing."""

        del acknowledge, kind, client_connector
        return f"{host}:{port}".encode()


class _SampleOperationRenderer(core.BaseOperationRenderer):
    """Concrete BaseOperationRenderer subclass for testing operation dispatch."""

    def render_exec_command(self, command: str) -> str:
        """Render shell command payload."""

        return f"CMD:{command}"

    def render_exec_code(self, code: str) -> str:
        """Render code evaluation payload."""

        return f"CODE:{code}"

    def render_store_file(self, data_b64: str, target_path: str | None = None) -> str:
        """Render file storage payload."""

        return f"STORE:{data_b64}:{target_path}"

    def render_source_execution(self, source_code: str, *args: str) -> str:
        """Render source execution payload."""

        return f"SRC:{source_code}:{'|'.join(args)}"

    def render_binary_execution(self, data_b64: str, *args: str) -> str:
        """Render binary execution payload."""

        return f"BIN:{data_b64}:{'|'.join(args)}"


class TestPluginSupportHelpers:
    """Tests for validate_implant_launchers."""

    def test_validate_implant_launchers__existing_client_and_stager__passes(self, tmp_path: Path) -> None:
        """Validation succeeds when required client and stager files exist."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        fs.launchers.mkdir(parents=True, exist_ok=True)
        (fs.launchers / "client.py").write_text("# client", encoding="utf-8")
        (fs.launchers / "stager.py").write_text("# stager", encoding="utf-8")

        cfg = testing.create_dummy_implant_config(filesystem=fs, launcher_kind=config.LauncherKind.STAGED)

        core.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")

    def test_validate_implant_launchers__missing_stager_in_staged_mode__raises_parser_error(self, tmp_path: Path) -> None:
        """Validation fails fast when stager file is absent in STAGED mode."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        fs.launchers.mkdir(parents=True, exist_ok=True)
        (fs.launchers / "client.py").write_text("# client", encoding="utf-8")

        cfg = testing.create_dummy_implant_config(filesystem=fs, launcher_kind=config.LauncherKind.STAGED)

        with pytest.raises(config.ParserError, match="Stager launcher file does not exist"):
            core.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")

    def test_validate_implant_launchers__symlink_escaping_launchers_dir__raises_parser_error(self, tmp_path: Path) -> None:
        """Validation rejects client and stager symlinks escaping the launchers directory."""

        outside = tmp_path / "outside.py"
        outside.write_text("# secret", encoding="utf-8")

        assets_root = tmp_path / "assets"
        assets_root.mkdir()
        fs = contract.ImplantFilesystem.from_root(assets_root)
        fs.launchers.mkdir(parents=True, exist_ok=True)
        (fs.launchers / "client.py").symlink_to(outside)
        (fs.launchers / "stager.py").write_text("# stager", encoding="utf-8")

        cfg = testing.create_dummy_implant_config(filesystem=fs, launcher_kind=config.LauncherKind.STAGED)

        with pytest.raises(config.ParserError, match="escapes launchers directory"):
            core.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")

        (fs.launchers / "client.py").unlink()
        (fs.launchers / "client.py").write_text("# client", encoding="utf-8")
        (fs.launchers / "stager.py").unlink()
        (fs.launchers / "stager.py").symlink_to(outside)

        with pytest.raises(config.ParserError, match="escapes launchers directory"):
            core.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")


class TestAssetProcessor:
    """Tests for core.AssetProcessor discovery, containment, and loading."""

    def test_asset_processor__find_and_load_libraries_and_modules__resolves_contained_files(self, tmp_path: Path) -> None:
        """AssetProcessor resolves libraries and modules by extension and concatenates libraries."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        fs.libraries.mkdir(parents=True, exist_ok=True)
        fs.modules.mkdir(parents=True, exist_ok=True)
        (fs.libraries / "default.py").write_bytes(b"def helper(): pass")
        (fs.modules / "info.py").write_bytes(b"print('info')")

        processor = _SampleAssetProcessor(fs, library_extensions=(".py",), module_extensions=(".py",))

        lib_path = processor.find_library("default")
        mod_path = processor.find_module("info")

        assert lib_path == (fs.libraries / "default.py").resolve()
        assert mod_path == (fs.modules / "info.py").resolve()
        assert processor.load_all_libraries() == {"default.py": b"def helper(): pass"}
        assert processor.libraries == b"def helper(): pass"
        assert mod_path is not None
        assert processor.load_module(mod_path) == b"print('info')"

    def test_asset_processor__escaping_path__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """AssetProcessor rejects loading files outside the configured asset directory."""

        assets_root = tmp_path / "assets"
        assets_root.mkdir(parents=True, exist_ok=True)
        fs = contract.ImplantFilesystem.from_root(assets_root)
        fs.modules.mkdir(parents=True, exist_ok=True)
        outside = tmp_path / "outside.py"
        outside.write_bytes(b"escape")

        processor = _SampleAssetProcessor(fs, library_extensions=(".py",), module_extensions=(".py",))

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module(outside)

    def test_asset_processor__load_launcher_text__loads_contained_and_rejects_escape(self, tmp_path: Path) -> None:
        """load_launcher_text reads contained launcher files and rejects symlinks escaping launchers/."""

        assets_root = tmp_path / "assets"
        assets_root.mkdir(parents=True, exist_ok=True)
        fs = contract.ImplantFilesystem.from_root(assets_root)
        fs.launchers.mkdir(parents=True, exist_ok=True)
        (fs.launchers / "client.py").write_text("print('ok')", encoding="utf-8")

        outside = tmp_path / "outside.py"
        outside.write_text("secret", encoding="utf-8")
        (fs.launchers / "escaped.py").symlink_to(outside)

        processor = _SampleAssetProcessor(fs, library_extensions=(".py",), module_extensions=(".py",))

        assert processor.load_launcher_text("client.py") == "print('ok')"

        with pytest.raises(config.StorageValidationError, match="escapes launcher directory"):
            processor.load_launcher_text("escaped.py")


class TestBaseOperationRenderer:
    """Tests for core.BaseOperationRenderer operation dispatch and payload decoding."""

    def test_render_operation_command__all_supported_opcodes__dispatches_cleanly(self) -> None:
        """BaseOperationRenderer dispatches EXEC_COMMAND, EXEC_CODE, STORE_FILE, and payload ops."""

        renderer = _SampleOperationRenderer()
        utf8_b64 = util.convert_to_base64(b"echo hello")
        binary_b64 = util.convert_to_base64(b"\xff\xfe\x00\x01")

        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, "whoami") == "CMD:whoami"
        assert renderer.render_operation_command(config.OperationCode.EXEC_CODE, "1+1") == "CODE:1+1"
        assert renderer.render_operation_command(config.OperationCode.STORE_FILE, utf8_b64, "/tmp/a") == f"STORE:{utf8_b64}:/tmp/a"
        assert renderer.render_operation_command(config.OperationCode.LOAD_MODULE, utf8_b64, "arg1") == "SRC:echo hello:arg1"
        assert renderer.render_operation_command(config.OperationCode.EXEC_FILE, binary_b64) == f"BIN:{binary_b64}:"
