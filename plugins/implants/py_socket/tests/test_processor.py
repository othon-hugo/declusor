"""Unit tests verifying PySocketProcessor asset resolution, libraries, and modules."""

import ast
import struct
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from declusor import config, contract

import declusor_py_socket as py_socket


class TestPySocketProcessor:
    """Tests for PySocketProcessor asset loading, traversal prevention, and stager rendering."""

    def test_load_all_libraries__valid_directory__returns_mapping(self, tmp_path: Path) -> None:
        """Verify load_all_libraries loads all valid Python library scripts into a mapping."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "a.py").write_bytes(b"# library a")
        (libraries / "b.py").write_bytes(b"# library b")
        (libraries / "ignored.txt").write_bytes(b"ignored")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        loaded = processor.load_all_libraries()

        assert loaded == {
            "a.py": b"# library a",
            "b.py": b"# library b",
        }

    def test_load_all_libraries__missing_directory__returns_empty_mapping(self, tmp_path: Path) -> None:
        """Verify load_all_libraries returns empty dictionary when libraries directory does not exist."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.load_all_libraries() == {}

    def test_load_library__valid_name__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_library loads a specific library by name."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "default.py").write_bytes(b"# library default")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.load_library("default.py") == b"# library default"

    def test_load_library__relative_path_traversal__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_library rejects relative dot-dot path traversal attempts."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (tmp_path / "secret.py").write_bytes(b"# secret")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes library directory"):
            processor.load_library("../secret.py")

    def test_load_library__absolute_path_traversal__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_library rejects absolute path outside the permitted libraries directory."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        secret_file = tmp_path / "secret.py"
        secret_file.write_bytes(b"# secret")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes library directory"):
            processor.load_library(str(secret_file))

    def test_libraries__concatenates_all_libraries_with_double_newline(self, tmp_path: Path) -> None:
        """Verify libraries concatenates all standard library scripts."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "a.py").write_bytes(b"# library a")
        (libraries / "b.py").write_bytes(b"# library b")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.libraries == b"# library a\n\n# library b"

    def test_load_module__valid_name__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_module reads modules from the designated modules directory."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        (modules / "info.py").write_bytes(b"# info module")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.load_module("info.py") == b"# info module"

    def test_load_module__relative_and_absolute_traversal__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_module rejects relative and absolute path traversal escapes."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        outside_file = tmp_path / "outside.py"
        outside_file.write_bytes(b"outside")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module("../outside.py")

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module(str(outside_file))

    def test_load_module__unauthorized_extension__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_module rejects unauthorized file extensions."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        (modules / "bad.sh").write_bytes(b"bad")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="Unsupported module file extension"):
            processor.load_module("bad.sh")

    def test_render_launcher__valid_parameters__substitutes_template_variables(self, tmp_path: Path) -> None:
        """Verify render_launcher formats launcher script template with canonical DECLUSOR_* placeholders."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        launcher = launchers / "py_socket_client.py"
        launcher.write_text("HOST = '$DECLUSOR_HOST'\nPORT = int('$DECLUSOR_PORT')\nACK = bytes.fromhex('$DECLUSOR_ACK')", encoding="utf-8")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\x01\x02")
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert decoded == "HOST = '127.0.0.1'\nPORT = int('9000')\nACK = bytes.fromhex('0102')"

    def test_render_launcher__staged_kind__substitutes_stager_template(self, tmp_path: Path) -> None:
        """Verify render_launcher formats stager script template with host and port."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        stager = launchers / "py_socket_stager.py"
        stager.write_text("s = connect(('$DECLUSOR_HOST', $DECLUSOR_PORT))", encoding="utf-8")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\x01\x02", kind=config.LauncherKind.STAGED)

        assert rendered == b"s = connect(('127.0.0.1', 9000))"

    def test_render_launcher__substitutes_channel_template_variables(self, tmp_path: Path) -> None:
        """Verify render_launcher formats channel placeholders with numeric ChannelType values."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        launcher = launchers / "py_socket_client.py"
        launcher.write_text(
            "CH_EXIT = int('$DECLUSOR_CH_EXIT')\n"
            "CH_STDOUT = int('$DECLUSOR_CH_STDOUT')\n"
            "CH_HEARTBEAT = int('$DECLUSOR_CH_HEARTBEAT')\n"
            "MAX_TLV_FRAME_SIZE = int('$DECLUSOR_MAX_TLV_FRAME_SIZE')\n",
            encoding="utf-8",
        )

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\x01\x02")
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert f"CH_EXIT = int('{config.ChannelType.PROCESS_EXIT.value}')" in decoded
        assert f"CH_STDOUT = int('{config.ChannelType.STDOUT.value}')" in decoded
        assert f"CH_HEARTBEAT = int('{config.ChannelType.HEARTBEAT.value}')" in decoded
        assert f"MAX_TLV_FRAME_SIZE = int('{config.MAX_TLV_FRAME_SIZE}')" in decoded

    def test_render_launcher__client_rejects_oversized_header_before_reading_body(self) -> None:
        """Run the generated client's frame reader and verify oversized bodies are never read."""

        implant = py_socket.PySocketImplant
        filesystem = implant.build_config("127.0.0.1", 9000, implant.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)
        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"ack")
        source = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")
        namespace: dict[str, object] = {"__name__": "test_launcher"}
        exec(compile(source, "<generated-client>", "exec"), namespace)
        read_frame = cast(Callable[[object], tuple[int, bytes] | None], namespace["_read_frame"])
        incoming = struct.pack(">BI", config.ChannelType.STDIN, config.MAX_TLV_FRAME_SIZE + 1)

        class _SingleHeaderChannel:
            def __init__(self, header: bytes) -> None:
                self._header = header
                self.read_calls = 0

            def read_exact(self, n: int) -> bytes | None:
                self.read_calls += 1
                assert n == 5
                return self._header

        chan = _SingleHeaderChannel(incoming)

        with pytest.raises(ValueError, match="TLV frame payload exceeds maximum size"):
            read_frame(chan)

        assert chan.read_calls == 1

    def test_render_launcher__frame_size_guard__is_present_in_generated_client(self) -> None:
        """Verify the generated agent rejects oversized inbound and outbound TLV frames."""

        plugin = py_socket.PySocketImplant
        filesystem = plugin.build_config("127.0.0.1", 9000, plugin.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)
        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"ack")
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert f"MAX_TLV_FRAME_SIZE = int('{config.MAX_TLV_FRAME_SIZE}')" in decoded
        assert "if length > MAX_TLV_FRAME_SIZE:" in decoded
        assert "if len(data) > MAX_TLV_FRAME_SIZE:" in decoded

    def test_render_launcher__sanitizes_comments_docstrings_annotations_and_asserts(self, tmp_path: Path) -> None:
        """Verify render_launcher strips comments, docstrings, type annotations, and asserts."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        launcher = launchers / "py_socket_client.py"
        launcher.write_text(
            '# Development comment\n"""Module docstring."""\n'
            'def ping(val: int) -> bool:\n    """Function docstring."""\n    assert val > 0\n    return True\n'
            "HOST = '$DECLUSOR_HOST'\n",
            encoding="utf-8",
        )

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\x01\x02")
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert "Development comment" not in decoded
        assert "Module docstring" not in decoded
        assert "Function docstring" not in decoded
        assert "assert val > 0" not in decoded
        assert ": int" not in decoded
        assert "-> bool" not in decoded
        assert "HOST = '127.0.0.1'" in decoded

    def test_find_module__with_extension_and_without_extension__finds_target_module(self, tmp_path: Path) -> None:
        """find_module resolves target module path both with and without .py extension."""

        modules = tmp_path / "modules" / "discovery"
        modules.mkdir(parents=True)
        mod_file = modules / "sysinfo.py"
        mod_file.write_bytes(b"# sysinfo")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.find_module("discovery/sysinfo") == mod_file
        assert processor.find_module("discovery/sysinfo.py") == mod_file

    def test_find_module__with_modules_prefix__normalizes_and_finds_module(self, tmp_path: Path) -> None:
        """find_module strips leading modules/ prefix to support autocompleted asset paths."""

        modules = tmp_path / "modules" / "discovery"
        modules.mkdir(parents=True)
        mod_file = modules / "sysinfo.py"
        mod_file.write_bytes(b"# sysinfo")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.find_module("modules/discovery/sysinfo") == mod_file
        assert processor.find_module("modules/discovery/sysinfo.py") == mod_file

    def test_render_launcher__injects_client_connector_without_transport_coupling(self) -> None:
        """Verify staged and stageless launchers inject any transport-provided client connector."""

        implant = py_socket.PySocketImplant
        filesystem = implant.build_config("127.0.0.1", 9000, implant.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)
        connector = 'def _connect():\n    return "custom_channel"'

        staged = processor.render_launcher(
            "127.0.0.1",
            9000,
            kind=config.LauncherKind.STAGED,
            client_connector=connector,
        ).decode("utf-8")
        assert "'" not in staged
        assert "\n" not in staged
        assert "def _connect" not in staged
        assert "$DECLUSOR_" not in staged

        stageless = bytes.fromhex(
            processor.render_launcher(
                "127.0.0.1",
                9000,
                acknowledge=b"ack",
                kind=config.LauncherKind.STAGELESS,
                client_connector=connector,
            ).decode("ascii")
        ).decode("utf-8")
        assert "def _connect():" in stageless
        assert "$DECLUSOR_" not in stageless

    def test_assets__module_parity_and_python36_ast_compatibility(self) -> None:
        """Verify 1:1 module parity with shell_socket and Python 3.6+ AST compatibility across py_socket assets."""

        py_root = Path(__file__).parent.parent / "src" / "declusor_py_socket" / "assets"
        sh_modules_root = Path(__file__).parents[2] / "shell_socket" / "src" / "declusor_shell_socket" / "assets" / "modules"

        py_modules = {p.relative_to(py_root / "modules").with_suffix("").as_posix() for p in (py_root / "modules").rglob("*.py")}
        sh_modules = {p.relative_to(sh_modules_root).with_suffix("").as_posix() for p in sh_modules_root.rglob("*.sh")}
        assert py_modules == sh_modules
        assert len(py_modules) == 16

        pep585_builtins = {"list", "dict", "set", "frozenset", "tuple", "type"}

        def _check_annotation(node: ast.AST | None, file_path: Path) -> None:
            if node is None:
                return
            for sub in ast.walk(node):
                if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr):
                    raise AssertionError(f"PEP 604 union '|' in annotation in {file_path}")
                if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) and sub.value.id in pep585_builtins:
                    raise AssertionError(f"PEP 585 builtin generic '{sub.value.id}[...]' in {file_path}")

        def _check_ast_tree(tree: ast.AST, file_path: Path) -> None:
            for node in ast.walk(tree):
                assert not isinstance(node, ast.Match), f"match/case found in {file_path}"
                assert not isinstance(node, ast.NamedExpr), f"walrus ':=' found in {file_path}"
                if isinstance(node, ast.AnnAssign):
                    _check_annotation(node.annotation, file_path)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _check_annotation(node.returns, file_path)
                    for arg in node.args.posonlyargs + node.args.args + node.args.kwonlyargs:
                        _check_annotation(arg.annotation, file_path)
                    if node.args.vararg:
                        _check_annotation(node.args.vararg.annotation, file_path)
                    if node.args.kwarg:
                        _check_annotation(node.args.kwarg.annotation, file_path)
                elif (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "exec"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    inner_tree = ast.parse(node.args[0].value, filename=f"{file_path}<exec>", feature_version=(3, 6))
                    _check_ast_tree(inner_tree, file_path)

        for asset_file in sorted(py_root.rglob("*.py")):
            tree = ast.parse(asset_file.read_text(encoding="utf-8"), filename=str(asset_file), feature_version=(3, 6))
            _check_ast_tree(tree, asset_file)

    def test_render_launcher__empty_connector__synthesizes_default_tcp_connector(self) -> None:
        """When client_connector is omitted, rendered stageless launcher still defines a runnable _connect()."""

        implant = py_socket.PySocketImplant
        filesystem = implant.build_config("127.0.0.1", 9000, implant.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\x01\x02", client_connector="")
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert "def _connect(" in decoded

    def test_render_launcher__stager_rejects_zero_length_and_client_aborts_on_library_error(self) -> None:
        """Stager rejects length <= 0 and client closes without sending ACK if library execution fails."""

        implant = py_socket.PySocketImplant
        filesystem = implant.build_config("127.0.0.1", 9000, implant.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)

        stager = processor.render_launcher("127.0.0.1", 9000, kind=config.LauncherKind.STAGED).decode("utf-8")
        assert "ln<=0" in stager
        assert "'" not in stager
        assert "\n" not in stager

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\xaa" * 32, kind=config.LauncherKind.STAGELESS)
        source = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")
        namespace: dict[str, object] = {"__name__": "test_lib_fail"}
        exec(compile(source, "<generated-client>", "exec"), namespace)

        class _FakeChan:
            def __init__(self, frames: list[bytes]) -> None:
                self._buf = bytearray(b"".join(frames))
                self.written = bytearray()
                self.closed = False

            def read_exact(self, n: int) -> bytes | None:
                if len(self._buf) < n:
                    return None
                out = bytes(self._buf[:n])
                del self._buf[:n]
                return out

            def write(self, data: bytes) -> None:
                self.written.extend(data)

            def close(self) -> None:
                self.closed = True

        bad_lib = b"raise RuntimeError('lib boom')"
        bad_frame = struct.pack(">BI", int(config.ChannelType.STDIN), len(bad_lib)) + bad_lib
        chan = _FakeChan([bad_frame])
        namespace["_chan"] = chan
        main_fn = cast(Callable[[], None], namespace["main"])
        main_fn()

        assert chan.closed is True
        assert (b"\xaa" * 32) not in chan.written

    def test_render_launcher__symlink_escaping_launchers_dir__raises_launcher_delivery_error(self, tmp_path: Path) -> None:
        """Both STAGED and STAGELESS launcher rendering reject symlinks escaping launchers/."""

        outside = tmp_path / "outside_secret.txt"
        outside.write_text("secret", encoding="utf-8")

        assets_root = tmp_path / "assets"
        assets_root.mkdir()
        launchers = assets_root / "launchers"
        launchers.mkdir()
        (launchers / "py_socket_client.py").symlink_to(outside)
        (launchers / "py_socket_stager.py").symlink_to(outside)

        fs = contract.ImplantFilesystem.from_root(assets_root)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.LauncherDeliveryError):
            processor.render_launcher("127.0.0.1", 9000, kind=config.LauncherKind.STAGELESS)

        with pytest.raises(config.LauncherDeliveryError):
            processor.render_launcher("127.0.0.1", 9000, kind=config.LauncherKind.STAGED)
