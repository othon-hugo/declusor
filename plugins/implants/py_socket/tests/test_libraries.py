"""Unit tests verifying py_socket helper library integrity and execution."""

import base64
import importlib.util
import io
import marshal
import sys
from pathlib import Path
from types import ModuleType

import pytest


def _load_std_helper_module() -> ModuleType:
    helper_path = Path(__file__).parent.parent / "src" / "declusor_py_socket" / "assets" / "libraries" / "default.py"
    spec = importlib.util.spec_from_file_location("py_socket_library_default", helper_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


std_helpers = _load_std_helper_module()


class TestPySocketStdHelpersEncoding:
    """Unit tests for encoding and decoding primitives."""

    def test_decode_base64__empty_input__returns_empty_bytes(self) -> None:
        """Verify empty input to decode_base64 returns empty bytes."""

        assert std_helpers.decode_base64("") == b""
        assert std_helpers.decode_base64(b"") == b""

    def test_decode_base64__valid_input__decodes_to_bytes(self) -> None:
        """Verify valid Base64 string or bytes decodes to raw bytes."""

        raw = b"hello declusor"
        b64_str = base64.b64encode(raw).decode("ascii")

        assert std_helpers.decode_base64(b64_str) == raw
        assert std_helpers.decode_base64(b64_str.encode("ascii")) == raw

    def test_encode_base64__valid_input__encodes_to_ascii_string(self) -> None:
        """Verify encode_base64 converts bytes to an ASCII string."""

        raw = b"test payload 123"
        expected = base64.b64encode(raw).decode("ascii")

        assert std_helpers.encode_base64(raw) == expected

    def test_hash_value__string_and_bytes__produces_matching_sha256(self) -> None:
        """Verify hash_value calculates deterministic SHA-256 for strings and bytes."""

        h1 = std_helpers.hash_value("sample text")
        h2 = std_helpers.hash_value(b"sample text")

        assert h1 == h2
        assert len(h1) == 64


class TestPySocketStdHelpersStorage:
    """Unit tests for storage and removal primitives."""

    def test_store_file__with_target_path__writes_bytes_and_returns_path(self, tmp_path: Path) -> None:
        """Verify store_file writes raw bytes to the specified target path."""

        target = tmp_path / "out.bin"
        content = b"stored binary content"

        result_path = std_helpers.store_file(content, str(target))

        assert result_path == str(target)
        assert target.read_bytes() == content

    def test_store_file__missing_parent_dir__returns_empty_and_reports_stderr(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Verify store_file returns empty string and emits stderr diagnostic on OSError."""

        target = tmp_path / "nonexistent_dir" / "out.bin"

        result_path = std_helpers.store_file(b"data", str(target))

        assert result_path == ""
        assert "[py_socket error]" in capsys.readouterr().err

    def test_store_file__without_target_path__generates_temp_file(self) -> None:
        """Verify store_file generates an ephemeral path when target_path is omitted."""

        content = b"ephemeral content 456"
        result_path = std_helpers.store_file(content)

        try:
            assert Path(result_path).exists()
            assert Path(result_path).read_bytes() == content
        finally:
            std_helpers.remove_file(result_path)

    def test_remove_file__existing_and_nonexistent__handles_safely(self, tmp_path: Path) -> None:
        """Verify remove_file unlinks existing file and suppresses errors on nonexistent paths."""

        test_file = tmp_path / "to_delete.txt"
        test_file.write_text("temporary")
        assert test_file.exists()

        std_helpers.remove_file(str(test_file))
        assert not test_file.exists()

        # Should not raise for non-existent file
        std_helpers.remove_file(str(tmp_path / "nonexistent.bin"))

    def test_read_file__valid_empty_missing_and_oversized__emits_expected_envelopes(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Verify read_file emits OK:<b64> for valid/empty files and ERR:<reason> for errors."""

        sample = tmp_path / "data.bin"
        raw = b"\x00hello\xff"
        sample.write_bytes(raw)

        std_helpers.read_file(str(sample))
        assert capsys.readouterr().out.strip() == f"OK:{base64.b64encode(raw).decode('ascii')}"

        empty = tmp_path / "empty.bin"
        empty.write_bytes(b"")
        std_helpers.read_file(str(empty))
        assert capsys.readouterr().out.strip() == "OK:"

        std_helpers.read_file(str(tmp_path / "missing.bin"))
        assert capsys.readouterr().out.strip().startswith("ERR:file does not exist:")

        std_helpers.read_file(str(sample), max_bytes=2)
        assert "ERR:file exceeds maximum size limit" in capsys.readouterr().out.strip()

    def test_compress_and_decompress_gzip(self) -> None:
        """Verify gzip compression and decompression roundtrip and silent handling."""
        data = b"Declusor telemetry payload data"
        compressed = std_helpers.compress_gzip(data)
        assert compressed != data
        decompressed = std_helpers.decompress_gzip(compressed)
        assert decompressed == data

        # Invalid compressed data returns empty bytes without raising
        assert std_helpers.decompress_gzip(b"not a valid gzip stream") == b""

    def test_archive_and_extract_dir(self, tmp_path: Path) -> None:
        """Verify directory archiving and extraction roundtrip and silent error handling."""
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "file1.txt").write_text("content1")
        (src_dir / "file2.txt").write_text("content2")

        archive = std_helpers.archive_dir(str(src_dir))
        assert len(archive) > 0

        dest_dir = tmp_path / "extracted"
        assert std_helpers.extract_archive(archive, str(dest_dir)) == str(dest_dir)
        assert (dest_dir / "file1.txt").read_text() == "content1"
        assert (dest_dir / "file2.txt").read_text() == "content2"

        # Invalid archive extraction returns empty string silently
        assert std_helpers.extract_archive(b"corrupt archive", str(dest_dir)) == ""

    def test_fetch_url_silent_failure(self) -> None:
        """Verify fetch_url returns empty bytes on unreachable connection without raising."""

        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            closed_port = probe.getsockname()[1]

        assert std_helpers.fetch_url(f"http://127.0.0.1:{closed_port}/nonexistent", timeout=0.1) == b""

    def test_run_command_fallback_execution(self) -> None:
        """Verify run_command executes argv directly and run_command_fallbacks tries candidates."""
        direct = std_helpers.run_command(["python3", "--version"])
        assert direct.startswith("Python ")

        result = std_helpers.run_command_fallbacks(["nonexistent_cmd_xyz", "python3 --version", "echo fallback"])
        assert result != ""

        # Returns empty string when all candidates fail
        assert std_helpers.run_command_fallbacks(["cmd_invalid_1", "cmd_invalid_2"]) == ""


class TestPySocketStdHelpersExecution:
    """Unit tests for execution primitives."""

    def test_execute_source__valid_code__executes_in_scope(self) -> None:
        """Verify execute_source compiles and executes Python code in scope."""

        scope: dict[str, object] = {}
        std_helpers.execute_source("foo_var = 12345", scope=scope)
        assert scope["foo_var"] == 12345

    def test_execute_source__syntax_error__handles_cleanly(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Verify execute_source catches and prints syntax errors without terminating."""

        std_helpers.execute_source("def invalid syntax:")
        captured = capsys.readouterr()
        assert "[py_socket error] SyntaxError:" in captured.err

    def test_execute_bytecode__valid_code_object__executes_in_scope(self) -> None:
        """Verify execute_bytecode unmarshals and executes serialized bytecode."""

        code = compile("marshaled_var = 9999", "<test>", "exec")
        code_bytes = marshal.dumps(code)

        scope: dict[str, object] = {}
        std_helpers.execute_bytecode(code_bytes, scope=scope)
        assert scope["marshaled_var"] == 9999

    def test_execute_binary__executable_script__runs_and_cleans_up(self, tmp_path: Path) -> None:
        """Verify execute_binary executes binary payload and cleans up when cleanup=True."""

        script_path = tmp_path / "test_exec.sh"
        script_path.write_text("#!/bin/sh\necho 'binary execution ok'\n")

        std_helpers.execute_binary(str(script_path), cleanup=True)
        assert not script_path.exists()

    def test_execute_system_command__runs_shell_command(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Verify execute_system_command runs shell commands and flushes stdout."""

        std_helpers.execute_system_command("echo 'test system command'")
        captured = capsys.readouterr()
        assert "test system command" in captured.out

    def test_execute_system_command__with_buffer__writes_binary_to_buffer(self) -> None:
        """Verify execute_system_command writes directly to output_buffer."""

        fake_buffer = io.BytesIO()
        std_helpers.execute_system_command("echo 'buffered test'", output_buffer=fake_buffer)
        assert b"buffered test" in fake_buffer.getvalue()


class TestPySocketStdHelpersUtilities:
    """Unit tests for presentation and diagnostic utility helpers."""

    def test_label__prints_header_and_content(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Verify label outputs uppercase title with underline and content."""

        std_helpers.label("Status", "All systems operational")
        captured = capsys.readouterr()
        assert "STATUS" in captured.out
        assert "------" in captured.out
        assert "All systems operational" in captured.out

    def test_format_table__formats_aligned_columns(self) -> None:
        """Verify format_table formats headers and rows with aligned column padding."""

        headers = ["ID", "Name", "Status"]
        rows = [["1", "Alice", "Active"], ["2", "Bob", "Pending"]]
        table = std_helpers.format_table(headers, rows)

        assert "ID  Name   Status" in table
        assert "1   Alice  Active" in table
        assert "2   Bob    Pending" in table

    def test_get_system_summary__returns_required_keys(self) -> None:
        """Verify get_system_summary returns system diagnostic dictionary with expected keys."""

        summary = std_helpers.get_system_summary()
        assert isinstance(summary, dict)
        assert "platform" in summary
        assert "architecture" in summary
        assert "release" in summary
        assert "python_version" in summary
        assert "username" in summary
        assert "pid" in summary

    def test_parity_helpers__encoding_user_and_have(self) -> None:
        """Verify default.sh parity aliases and basic capability helpers."""

        assert std_helpers.have("python3") is True
        assert std_helpers.have("definitely_nonexistent_binary_xyz_999") is False
        assert std_helpers.decode_b64(std_helpers.encode_b64(b"parity")) == b"parity"
        assert std_helpers.get_current_user() != ""
        assert std_helpers.CURRENT_USER == std_helpers.get_current_user()

    def test_run_safe_find__respects_maxdepth_including_dirs_at_boundary(self, tmp_path: Path) -> None:
        """Verify run_safe_find includes directories at maxdepth and excludes deeper children."""

        level1 = tmp_path / "dir1"
        level2 = level1 / "dir2"
        level3 = level2 / "dir3"
        level3.mkdir(parents=True)
        (tmp_path / "f1.txt").write_text("1")
        (level1 / "f2.txt").write_text("2")
        (level2 / "f3.txt").write_text("3")

        found_d1 = set(std_helpers.run_safe_find(str(tmp_path), maxdepth=1))
        assert str(level1) in found_d1
        assert str(tmp_path / "f1.txt") in found_d1
        assert str(level2) not in found_d1
        assert str(level1 / "f2.txt") not in found_d1

        found_d2 = set(std_helpers.run_safe_find(str(tmp_path), maxdepth=2))
        assert str(level2) in found_d2
        assert str(level1 / "f2.txt") in found_d2
        assert str(level3) not in found_d2
        assert str(level2 / "f3.txt") not in found_d2

    def test_perms_helpers__list_format_and_table(self, tmp_path: Path) -> None:
        """Verify list_perms, format_perms, and format_perms_table handle files with spaces."""

        sample = tmp_path / "file with spaces.txt"
        sample.write_text("data")

        listed = std_helpers.list_perms(str(tmp_path))
        assert str(sample) in listed

        formatted = std_helpers.format_perms([str(sample)])
        assert ";" in formatted
        assert str(sample) in formatted

        table = std_helpers.format_perms_table([str(sample)])
        assert ";" not in table
        assert str(sample) in table

    def test_execute_source__with_argv__restores_sys_argv(self) -> None:
        """Verify execute_source sets sys.argv temporarily and restores it afterward."""

        original_argv = list(sys.argv)
        scope: dict[str, object] = {}
        std_helpers.execute_source("import sys\ncaptured = list(sys.argv)", scope=scope, argv=["<remote>", "--flag", "val"])

        assert scope["captured"] == ["<remote>", "--flag", "val"]
        assert sys.argv == original_argv

    def test_run_command__preserves_stdout_on_nonzero_exit_unless_required(self) -> None:
        """Verify run_command keeps stdout on non-zero exit by default and filters when require_zero_exit=True."""

        cmd = [sys.executable, "-c", "import sys; print('partial_out'); sys.exit(1)"]
        assert std_helpers.run_command(cmd) == "partial_out"
        assert std_helpers.run_command(cmd, require_zero_exit=True) == ""

    def test_store_file__enforces_0600_unique_ephemeral_and_rejects_symlinks(self, tmp_path: Path) -> None:
        """store_file sets mode 0600, creates unique ephemeral names, and refuses symlinks."""

        target = tmp_path / "secret.bin"
        stored = std_helpers.store_file(b"data", str(target))
        assert stored == str(target)
        assert (target.stat().st_mode & 0o777) == 0o600

        victim = tmp_path / "victim.bin"
        victim.write_bytes(b"keep")
        symlink = tmp_path / "link.bin"
        symlink.symlink_to(victim)
        assert std_helpers.store_file(b"evil", str(symlink)) == ""
        assert victim.read_bytes() == b"keep"

        eph1 = std_helpers.store_file(b"same-bytes")
        eph2 = std_helpers.store_file(b"same-bytes")
        try:
            assert eph1 != eph2
            assert (Path(eph1).stat().st_mode & 0o777) == 0o600
        finally:
            std_helpers.remove_file(eph1)
            std_helpers.remove_file(eph2)

    def test_extract_tar_safely__fallback_blocks_traversal_and_symlink_chain(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Manual tar fallback blocks '../' members and multi-step symlink escapes."""

        import inspect
        import tarfile

        real_sig = inspect.signature
        monkeypatch.setattr(inspect, "signature", lambda _fn: real_sig(lambda *_a, **_kw: None))

        outside = tmp_path / "outside"
        outside.mkdir()
        dest = tmp_path / "dest"
        dest.mkdir()

        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            sym = tarfile.TarInfo("sub")
            sym.type = tarfile.SYMTYPE
            sym.linkname = str(outside)
            tar.addfile(sym)

            esc = tarfile.TarInfo("sub/pwn.txt")
            data = b"pwned"
            esc.size = len(data)
            tar.addfile(esc, io.BytesIO(data))

        assert std_helpers.extract_archive(buf.getvalue(), str(dest)) == ""
        assert not (outside / "pwn.txt").exists()

    def test_stream_process_output__kills_child_when_send_frame_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Subprocess is killed instead of hanging when streaming output raises."""

        import subprocess
        import time

        def boom(_ch: int, _data: bytes) -> None:
            raise RuntimeError("broken pipe")

        monkeypatch.setitem(std_helpers.__dict__, "_send_frame", boom)
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; print('x' * 5000, flush=True); time.sleep(30)"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        start = time.monotonic()
        with pytest.raises(RuntimeError, match="broken pipe"):
            std_helpers._stream_process_output(proc)

        assert time.monotonic() - start < 5.0
        assert proc.poll() is not None

    def test_stream_process_output__flushes_small_incremental_chunks_before_process_exit(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Small stdout chunks must stream promptly via read1 instead of blocking until 4 KiB or EOF."""

        import subprocess
        import time

        received: list[tuple[float, bytes]] = []
        start = time.monotonic()

        def capture(_ch: int, data: bytes) -> None:
            received.append((time.monotonic() - start, data))

        monkeypatch.setitem(std_helpers.__dict__, "_send_frame", capture)
        proc = subprocess.Popen(
            [sys.executable, "-c", "import sys, time; sys.stdout.write('first_line\\n'); sys.stdout.flush(); time.sleep(1.5)"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        std_helpers._stream_process_output(proc)

        assert received
        assert b"first_line\n" in received[0][1]
        assert received[0][0] < 0.8

    def test_execute_system_command_and_binary__transport_os_error_propagates_and_cleans_up(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Transport OSError raised while streaming propagates out of execute_system_command and execute_binary with cleanup."""

        def broken_pipe(_ch: int, _data: bytes) -> None:
            raise BrokenPipeError("c2 gone")

        monkeypatch.setitem(std_helpers.__dict__, "_send_frame", broken_pipe)

        with pytest.raises(BrokenPipeError, match="c2 gone"):
            std_helpers.execute_system_command("echo hi")

        script_path = tmp_path / "run_and_clean.sh"
        script_path.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")

        with pytest.raises(BrokenPipeError, match="c2 gone"):
            std_helpers.execute_binary(str(script_path), cleanup=True)

        assert not script_path.exists()

    def test_run_safe_find__multiple_slashes_or_empty_root__normalizes_safely(self, tmp_path: Path) -> None:
        """Empty root returns [] and roots with repeated slashes normalize cleanly without skewing depth."""

        assert std_helpers.run_safe_find("") == []

        sample = tmp_path / "item.txt"
        sample.write_text("ok", encoding="utf-8")

        found = std_helpers.run_safe_find(str(tmp_path) + "///", maxdepth=1)
        assert str(sample) in found
