"""Unit tests for shared implant SDK helpers in declusor.sdk.implant."""

from dataclasses import dataclass
from pathlib import Path

import pytest

from declusor import config, contract, sdk, testing, util


class _SampleAssetProcessor(sdk.AssetProcessor):
    """Concrete AssetProcessor subclass for testing asset resolution and loading."""

    def render_launcher(
        self,
        host: str,
        port: int,
        /,
        *,
        kind: config.LauncherKind = config.LauncherKind.STAGELESS,
        client_connector: str = "",
    ) -> bytes:
        """Return deterministic launcher bytes for testing."""

        del kind, client_connector
        return f"{host}:{port}".encode()


@dataclass(frozen=True)
class _DefaultRenderer(sdk.BaseOperationRenderer):
    """Renderer relying on the safe empty default supported_operations."""


@dataclass(frozen=True)
class _PythonStyleRenderer(sdk.BaseOperationRenderer):
    """Renderer enabling all operations with Python shebang classification."""

    _supported_operations: frozenset[config.OperationCode] = sdk.ALL_OPERATION_CODES
    native_shebang_tokens: tuple[str, ...] = ("python",)

    def render_exec_command(self, command: str) -> str:
        """Render shell command payload."""

        return f"CMD:{command}"

    def render_exec_code(self, code: str) -> str:
        """Render code evaluation payload."""

        return f"CODE:{code}"

    def render_store_file(self, data_b64: str, target_path: str | None = None) -> str:
        """Render file storage payload."""

        return f"STORE:{data_b64}:{target_path}"

    def render_read_file(self, remote_path: str) -> str:
        """Render remote file read payload."""

        return f"READ:{remote_path}"

    def render_source_execution(self, source_code: str, *args: str) -> str:
        """Render source execution payload."""

        return f"SRC:{source_code}:{'|'.join(args)}"

    def render_binary_execution(self, data_b64: str, *args: str) -> str:
        """Render binary execution payload."""

        return f"BIN:{data_b64}:{'|'.join(args)}"


class TestValidateImplantLaunchers:
    """Tests for sdk.validate_implant_launchers."""

    def test_validate_implant_launchers__existing_client_and_stager__passes(self, tmp_path: Path) -> None:
        """Validation succeeds when required client and stager files exist."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        fs.launchers.mkdir(parents=True, exist_ok=True)
        (fs.launchers / "client.py").write_text("# client", encoding="utf-8")
        (fs.launchers / "stager.py").write_text("# stager", encoding="utf-8")

        cfg = testing.create_dummy_implant_config(filesystem=fs, launcher_kind=config.LauncherKind.STAGED)

        sdk.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")

    def test_validate_implant_launchers__missing_stager_in_staged_mode__raises_parser_error(self, tmp_path: Path) -> None:
        """Validation fails fast when stager file is absent in STAGED mode."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        fs.launchers.mkdir(parents=True, exist_ok=True)
        (fs.launchers / "client.py").write_text("# client", encoding="utf-8")

        cfg = testing.create_dummy_implant_config(filesystem=fs, launcher_kind=config.LauncherKind.STAGED)

        with pytest.raises(config.ParserError, match="Stager launcher file does not exist"):
            sdk.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")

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
            sdk.validate_implant_launchers(cfg, client_filename="client.py", stager_filename="stager.py")


class TestAssetProcessor:
    """Tests for sdk.AssetProcessor discovery, containment, and loading."""

    def test_asset_processor__allows_empty_extensions(self, tmp_path: Path) -> None:
        """AssetProcessor permits implants without library or module extensions."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = _SampleAssetProcessor(fs, library_extensions=(), module_extensions=())

        assert processor.load_all_libraries() == {}
        assert processor.find_module("anything") is None

    def test_asset_processor__find_module_preserves_nested_modules_dir(self, tmp_path: Path) -> None:
        """Prefer literal assets/modules/modules/foo.py before stripping the 'modules/' prefix."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        nested = fs.modules / "modules"
        nested.mkdir(parents=True)
        expected_nested = nested / "foo.py"
        expected_nested.write_bytes(b"# nested")

        discovery = fs.modules / "discovery"
        discovery.mkdir(parents=True)
        expected_prefixed = discovery / "sysinfo.py"
        expected_prefixed.write_bytes(b"# sysinfo")

        processor = _SampleAssetProcessor(fs, library_extensions=(".py",), module_extensions=(".py",))

        assert processor.find_module("modules/foo") == expected_nested.resolve()
        assert processor.find_module("modules/discovery/sysinfo") == expected_prefixed.resolve()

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


class TestBaseOperationRenderer:
    """Tests for sdk.BaseOperationRenderer safe defaults, validation, and shebang routing."""

    def test_default_supported_operations__is_empty_and_returns_none(self) -> None:
        """Subclasses that omit _supported_operations return None safely instead of NotImplementedError."""

        renderer = _DefaultRenderer()

        assert renderer.supported_operations == frozenset()
        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, "id") is None

    def test_render_operation_command__all_supported_opcodes__dispatches_cleanly(self) -> None:
        """Explicitly enabled renderer dispatches all supported OperationCodes cleanly."""

        renderer = _PythonStyleRenderer()
        utf8_b64 = util.convert_to_base64(b"print('hi')")
        binary_b64 = util.convert_to_base64(b"\xff\xfe\x00\x01")

        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, "whoami") == "CMD:whoami"
        assert renderer.render_operation_command(config.OperationCode.EXEC_CODE, "1+1") == "CODE:1+1"
        assert renderer.render_operation_command(config.OperationCode.STORE_FILE, utf8_b64, "/tmp/a") == f"STORE:{utf8_b64}:/tmp/a"
        assert renderer.render_operation_command(config.OperationCode.READ_FILE, "/etc/hostname") == "READ:/etc/hostname"
        assert renderer.render_operation_command(config.OperationCode.LOAD_MODULE, utf8_b64, "arg1") == "SRC:print('hi'):arg1"
        assert renderer.render_operation_command(config.OperationCode.EXEC_FILE, binary_b64) == f"BIN:{binary_b64}:"

    def test_render_payload_execution__invalid_base64__raises_command_validation_error(self) -> None:
        """Malformed Base64 raises CommandValidationError instead of leaking binascii.Error."""

        renderer = _PythonStyleRenderer()

        with pytest.raises(config.CommandValidationError, match="Invalid Base64"):
            renderer.render_payload_execution("!!!not-base64!!!")

    def test_render_payload_execution__incompatible_shebang__routes_to_binary_execution(self) -> None:
        """UTF-8 scripts with an incompatible shebang are routed to binary execution."""

        renderer = _PythonStyleRenderer()
        bash_b64 = util.convert_to_base64(b"#!/bin/bash\necho hi\n")
        py_b64 = util.convert_to_base64(b"#!/usr/bin/env python3\nprint('hi')\n")
        plain_b64 = util.convert_to_base64(b"print('plain')\n")

        assert renderer.render_payload_execution(bash_b64) == f"BIN:{bash_b64}:"
        assert renderer.render_payload_execution(py_b64).startswith("SRC:#!/usr/bin/env python3")
        assert renderer.render_payload_execution(plain_b64).startswith("SRC:print('plain')")
