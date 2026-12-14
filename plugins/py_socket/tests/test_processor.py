"""Unit tests verifying PySocketProcessor asset resolution, libraries, and modules."""

import ast
import socket
import struct
import threading
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from declusor import config, contract, testing, transport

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

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        loaded = processor.load_all_libraries()

        assert loaded == {
            "a.py": b"# library a",
            "b.py": b"# library b",
        }

    def test_load_all_libraries__missing_directory__returns_empty_mapping(self, tmp_path: Path) -> None:
        """Verify load_all_libraries returns empty dictionary when libraries directory does not exist."""

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.load_all_libraries() == {}

    def test_load_library__valid_name__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_library loads a specific library by name."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "default.py").write_bytes(b"# library default")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.load_library("default.py") == b"# library default"

    def test_load_library__relative_path_traversal__raises_invalid_operation(self, tmp_path: Path) -> None:
        """Verify load_library rejects relative dot-dot path traversal attempts."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (tmp_path / "secret.py").write_bytes(b"# secret")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes library directory"):
            processor.load_library("../secret.py")

    def test_load_library__absolute_path_traversal__raises_invalid_operation(self, tmp_path: Path) -> None:
        """Verify load_library rejects absolute path outside the permitted libraries directory."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        secret_file = tmp_path / "secret.py"
        secret_file.write_bytes(b"# secret")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes library directory"):
            processor.load_library(str(secret_file))

    def test_libraries__concatenates_all_libraries_with_double_newline(self, tmp_path: Path) -> None:
        """Verify libraries concatenates all standard library scripts."""

        libraries = tmp_path / "libraries"
        libraries.mkdir(parents=True)
        (libraries / "a.py").write_bytes(b"# library a")
        (libraries / "b.py").write_bytes(b"# library b")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.libraries == b"# library a\n\n# library b"

    def test_load_module__valid_name__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_module reads modules from the designated modules directory."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        (modules / "info.py").write_bytes(b"# info module")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.load_module("info.py") == b"# info module"

    def test_load_module__relative_and_absolute_traversal__raises_invalid_operation(self, tmp_path: Path) -> None:
        """Verify load_module rejects relative and absolute path traversal escapes."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        outside_file = tmp_path / "outside.py"
        outside_file.write_bytes(b"outside")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module("../outside.py")

        with pytest.raises(config.StorageValidationError, match="escapes module directory"):
            processor.load_module(str(outside_file))

    def test_load_module__unauthorized_extension__raises_invalid_operation(self, tmp_path: Path) -> None:
        """Verify load_module rejects unauthorized file extensions."""

        modules = tmp_path / "modules"
        modules.mkdir(parents=True)
        (modules / "bad.sh").write_bytes(b"bad")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        with pytest.raises(config.StorageValidationError, match="Unsupported module file extension"):
            processor.load_module("bad.sh")

    def test_render_launcher__valid_parameters__substitutes_template_variables(self, tmp_path: Path) -> None:
        """Verify render_launcher formats launcher script template with host, port, and hex ACK."""

        launchers = tmp_path / "launchers"
        launchers.mkdir(parents=True)
        launcher = launchers / "py_socket_client.py"
        launcher.write_text("HOST = '$HOST'\nPORT = int('$PORT')\nACK = bytes.fromhex('$ACKNOWLEDGE')", encoding="utf-8")

        fs = contract.PluginFilesystem.from_root(tmp_path)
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

        fs = contract.PluginFilesystem.from_root(tmp_path)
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
            "MAX_TLV_FRAME_SIZE = int('$DECLUSOR_MAX_TLV_FRAME_SIZE')\n"
            "TRANSPORT = '$DECLUSOR_TRANSPORT'\n",
            encoding="utf-8",
        )

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"\x01\x02")
        decoded = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")

        assert f"CH_EXIT = int('{config.ChannelType.PROCESS_EXIT.value}')" in decoded
        assert f"CH_STDOUT = int('{config.ChannelType.STDOUT.value}')" in decoded
        assert f"CH_HEARTBEAT = int('{config.ChannelType.HEARTBEAT.value}')" in decoded
        assert f"MAX_TLV_FRAME_SIZE = int('{config.MAX_TLV_FRAME_SIZE}')" in decoded
        assert "TRANSPORT = 'tcp'" in decoded

    def test_render_launcher__client_rejects_oversized_header_before_reading_body(self) -> None:
        """Run the generated client's frame reader and verify oversized bodies are never read."""

        plugin = py_socket.PySocketPlugin
        filesystem = plugin.build_config("127.0.0.1", 9000, plugin.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)
        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"ack")
        source = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")
        namespace: dict[str, object] = {"__name__": "test_launcher"}
        exec(compile(source, "<generated-client>", "exec"), namespace)
        raw_channel_cls = cast(type[object], namespace["_RawChannel"])
        read_frame = cast(Callable[[object], tuple[int, bytes] | None], namespace["_read_frame"])
        incoming = struct.pack(">BI", config.ChannelType.STDIN, config.MAX_TLV_FRAME_SIZE + 1)
        sock = testing.DummySocket(incoming_bytes=incoming)
        chan = raw_channel_cls(sock)  # type: ignore[call-arg]

        with pytest.raises(ValueError, match="TLV frame payload exceeds maximum size"):
            read_frame(chan)

        assert len(sock.recv_calls) == 1

    def test_render_launcher__frame_size_guard__is_present_in_generated_client(self) -> None:
        """Verify the generated agent rejects oversized inbound and outbound TLV frames."""

        plugin = py_socket.PySocketPlugin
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
            "HOST = '$HOST'\n",
            encoding="utf-8",
        )

        fs = contract.PluginFilesystem.from_root(tmp_path)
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

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.find_module("discovery/sysinfo") == mod_file
        assert processor.find_module("discovery/sysinfo.py") == mod_file

    def test_find_module__with_modules_prefix__normalizes_and_finds_module(self, tmp_path: Path) -> None:
        """find_module strips leading modules/ prefix to support autocompleted asset paths."""

        modules = tmp_path / "modules" / "discovery"
        modules.mkdir(parents=True)
        mod_file = modules / "sysinfo.py"
        mod_file.write_bytes(b"# sysinfo")

        fs = contract.PluginFilesystem.from_root(tmp_path)
        processor = py_socket.PySocketProcessor(fs)

        assert processor.find_module("modules/discovery/sysinfo") == mod_file
        assert processor.find_module("modules/discovery/sysinfo.py") == mod_file

    def test_render_launcher__embeds_xor_and_hmac_transport_config(self) -> None:
        """Verify staged and stageless launchers embed active transport layer and hex key."""

        plugin = py_socket.PySocketPlugin
        filesystem = plugin.build_config("127.0.0.1", 9000, plugin.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)

        staged_xor = processor.render_launcher(
            "127.0.0.1",
            9000,
            kind=config.LauncherKind.STAGED,
            transport_layer=config.TransportLayer.XOR,
            transport_key=b"my-xor-key",
        ).decode("utf-8")
        assert "'" not in staged_xor
        assert '"xor"' in staged_xor
        assert b"my-xor-key".hex() in staged_xor
        assert "$DECLUSOR_" not in staged_xor

        stageless_hmac = bytes.fromhex(
            processor.render_launcher(
                "127.0.0.1",
                9000,
                acknowledge=b"ack",
                kind=config.LauncherKind.STAGELESS,
                transport_layer=config.TransportLayer.HMAC,
            ).decode("ascii")
        ).decode("utf-8")
        assert "TRANSPORT = 'hmac'" in stageless_hmac
        assert config.DEFAULT_HMAC_KEY.hex() in stageless_hmac

    def test_client_transport_channels__roundtrip_with_xor_and_hmac_transports(self) -> None:
        """Verify generated client _XorChannel and _HmacChannel interoperate with server transports."""

        plugin = py_socket.PySocketPlugin
        filesystem = plugin.build_config("127.0.0.1", 9000, plugin.extract_options({})).filesystem
        processor = py_socket.PySocketProcessor(filesystem)
        rendered = processor.render_launcher("127.0.0.1", 9000, acknowledge=b"ack")
        source = bytes.fromhex(rendered.decode("ascii")).decode("utf-8")
        namespace: dict[str, object] = {"__name__": "test_channels"}
        exec(compile(source, "<generated-client>", "exec"), namespace)

        xor_cls = cast(Callable[[socket.socket, bytes], object], namespace["_XorChannel"])
        hmac_cls = cast(Callable[[socket.socket, bytes], object], namespace["_HmacChannel"])

        # XOR roundtrip
        s_srv, s_cli = socket.socketpair()
        try:
            srv_transport = transport.XorTransport(transport.SocketTransport(s_srv), b"secret-xor")
            cli_chan = xor_cls(s_cli, b"secret-xor")
            srv_transport.write(b"hello-xor-1")
            srv_transport.write(b"hello-xor-2")
            assert cli_chan.read_exact(11) == b"hello-xor-1"  # type: ignore[attr-defined]
            assert cli_chan.read_exact(11) == b"hello-xor-2"  # type: ignore[attr-defined]
            cli_chan.write(b"reply-xor")  # type: ignore[attr-defined]
            assert srv_transport.read_exact(9) == b"reply-xor"
        finally:
            s_srv.close()
            s_cli.close()

        # HMAC mutual handshake + framed roundtrip
        s_srv2, s_cli2 = socket.socketpair()
        try:
            srv_hmac = transport.HmacTransport(transport.SocketTransport(s_srv2), b"secret-hmac", role="initiator")
            cli_hmac = hmac_cls(s_cli2, b"secret-hmac")
            errors: list[BaseException] = []

            def _run_client() -> None:
                try:
                    cli_hmac.establish()  # type: ignore[attr-defined]
                except BaseException as exc:
                    errors.append(exc)

            thread = threading.Thread(target=_run_client)
            thread.start()
            srv_hmac.establish()
            thread.join(timeout=5)
            assert not errors

            srv_hmac.write(b"hello-hmac")
            assert cli_hmac.read_exact(10) == b"hello-hmac"  # type: ignore[attr-defined]
            cli_hmac.write(b"reply-hmac")  # type: ignore[attr-defined]
            assert srv_hmac.read_exact(10) == b"reply-hmac"
        finally:
            s_srv2.close()
            s_cli2.close()

    def test_assets__module_parity_and_python36_ast_compatibility(self) -> None:
        """Verify 1:1 module parity with shell_socket and Python 3.6+ AST compatibility across py_socket assets."""

        py_root = Path(__file__).parent.parent / "assets"
        sh_modules_root = Path(__file__).parents[2] / "shell_socket" / "assets" / "modules"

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

        for asset_file in sorted(py_root.rglob("*.py")):
            tree = ast.parse(asset_file.read_text(encoding="utf-8"), filename=str(asset_file), feature_version=(3, 6))
            for node in ast.walk(tree):
                assert not isinstance(node, ast.Match), f"match/case found in {asset_file}"
                assert not isinstance(node, ast.NamedExpr), f"walrus ':=' found in {asset_file}"
                if isinstance(node, ast.AnnAssign):
                    _check_annotation(node.annotation, asset_file)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _check_annotation(node.returns, asset_file)
                    for arg in node.args.posonlyargs + node.args.args + node.args.kwonlyargs:
                        _check_annotation(arg.annotation, asset_file)
                    if node.args.vararg:
                        _check_annotation(node.args.vararg.annotation, asset_file)
                    if node.args.kwarg:
                        _check_annotation(node.args.kwarg.annotation, asset_file)
