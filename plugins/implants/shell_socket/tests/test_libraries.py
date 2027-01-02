"""Unit tests verifying shell_socket helper scripts and standard library concatenation."""

import base64
import subprocess
from pathlib import Path


def _std_sh_path() -> Path:
    return Path(__file__).parent.parent / "src" / "declusor_shell_socket" / "assets" / "libraries" / "default.sh"


def _run_in_std(command: str) -> subprocess.CompletedProcess[str]:
    std_path = _std_sh_path()
    script = f'. "{std_path}"\n{command}'

    return subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )


class TestShellSocketStdHelpersEncoding:
    """Unit tests for encoding and decoding primitives in default.sh."""

    def test_decode_b64__valid_input__decodes_to_bytes(self) -> None:
        """Verify decode_b64 decodes base64 string and piped input."""

        b64_str = base64.b64encode(b"hello declusor shell").decode()
        proc1 = _run_in_std(f'decode_b64 "{b64_str}"')
        assert proc1.stdout == "hello declusor shell"

        proc2 = _run_in_std(f'printf "%s" "{b64_str}" | decode_b64')
        assert proc2.stdout == "hello declusor shell"

    def test_encode_b64__valid_input__encodes_to_ascii(self) -> None:
        """Verify encode_b64 encodes raw input to base64 string."""

        proc = _run_in_std('printf "test payload" | encode_b64')
        expected = base64.b64encode(b"test payload").decode()
        assert proc.stdout.strip() == expected

    def test_hash_value__string_input__produces_sha256(self) -> None:
        """Verify hash_value calculates deterministic SHA-256."""

        proc = _run_in_std('printf "sample text" | hash_value')
        assert len(proc.stdout.strip()) == 64


class TestShellSocketStdHelpersStorage:
    """Unit tests for storage and removal primitives in default.sh."""

    def test_store_file__with_target_path__writes_bytes_and_returns_path(self, tmp_path: Path) -> None:
        """Verify store_file writes piped data to the specified destination path."""

        dest = tmp_path / "out.txt"
        proc = _run_in_std(f'printf "stored content" | store_file "{dest}"')

        assert proc.stdout.strip() == str(dest)
        assert dest.read_text() == "stored content"

    def test_store_file__without_target_path__generates_temp_file(self) -> None:
        """Verify store_file generates an ephemeral path when destination is omitted."""

        proc = _run_in_std('printf "ephemeral content" | store_file')
        stored_path = proc.stdout.strip()
        assert Path(stored_path).exists()
        assert Path(stored_path).read_text() == "ephemeral content"

        # Cleanup
        _run_in_std(f'remove_file "{stored_path}"')
        assert not Path(stored_path).exists()

    def test_remove_file__existing_and_nonexistent__handles_safely(self, tmp_path: Path) -> None:
        """Verify remove_file deletes target file and handles non-existent paths gracefully."""

        target = tmp_path / "to_delete.txt"
        target.write_text("temporary")
        assert target.exists()

        _run_in_std(f'remove_file "{target}"')
        assert not target.exists()

        # Non-existent file should exit with code 0
        proc = _run_in_std(f'remove_file "{tmp_path / "missing.txt"}"')
        assert proc.returncode == 0

    def test_read_file__valid_empty_missing_and_oversized__emits_expected_envelopes(self, tmp_path: Path) -> None:
        """Verify read_file emits OK:<b64> for valid/empty files and ERR:<reason> for errors."""

        sample = tmp_path / "data.bin"
        raw = b"\x00hello\xff"
        sample.write_bytes(raw)

        proc_ok = _run_in_std(f'read_file "{sample}"')
        assert proc_ok.returncode == 0
        assert proc_ok.stdout.strip() == f"OK:{base64.b64encode(raw).decode('ascii')}"

        empty = tmp_path / "empty.bin"
        empty.write_bytes(b"")
        proc_empty = _run_in_std(f'read_file "{empty}"')
        assert proc_empty.returncode == 0
        assert proc_empty.stdout.strip() == "OK:"

        proc_missing = _run_in_std(f'read_file "{tmp_path / "missing.bin"}"')
        assert proc_missing.returncode != 0
        assert proc_missing.stdout.strip().startswith("ERR:file does not exist:")

        proc_oversize = _run_in_std(f'read_file "{sample}" 2')
        assert proc_oversize.returncode != 0
        assert "ERR:file exceeds maximum size limit" in proc_oversize.stdout.strip()


class TestShellSocketStdHelpersExecution:
    """Unit tests for execution primitives in default.sh."""

    def test_execute_source__valid_script__executes_in_scope(self) -> None:
        """Verify execute_source evaluates shell code in the current shell scope."""

        proc = _run_in_std("execute_source 'VAR=42; echo val=$VAR'")
        assert "val=42" in proc.stdout

    def test_execute_source__with_arguments__forwards_positional_parameters(self) -> None:
        """Verify execute_source forwards positional arguments to the evaluated code."""

        proc = _run_in_std("execute_source 'echo arg1=$1 arg2=$2' 'foo' 'bar'")
        assert "arg1=foo arg2=bar" in proc.stdout

    def test_execute_binary__executable_script__runs_and_cleans_up(self, tmp_path: Path) -> None:
        """Verify execute_binary executes binary and unlinks it when --cleanup is passed."""

        script_path = tmp_path / "test_bin.sh"
        script_path.write_text("#!/bin/sh\necho 'binary run ok'\n")

        proc = _run_in_std(f'execute_binary --cleanup "{script_path}"')
        assert "binary run ok" in proc.stdout
        assert not script_path.exists()


class TestShellSocketStdHelpersUtilities:
    """Unit tests for formatting utilities in default.sh."""

    def test_column__formats_aligned_table(self) -> None:
        """Verify column formats delimiter-separated text into aligned columns."""

        proc = _run_in_std('printf "A;B\n123;4\n" | column -t -s ";"')
        assert "A" in proc.stdout
        assert "B" in proc.stdout

    def test_label__prints_header_and_content(self) -> None:
        """Verify label prints an underlined title before stream contents."""

        proc = _run_in_std('printf "payload data\n" | label "Header Title"')
        assert "HEADER TITLE" in proc.stdout
        assert "------------" in proc.stdout
        assert "payload data" in proc.stdout

    def test_label__with_positional_content__prints_title_and_content(self) -> None:
        """Verify label supports passing content directly as the second argument."""

        proc = _run_in_std('label "Status Summary" "All systems operational"')
        assert "STATUS SUMMARY" in proc.stdout
        assert "--------------" in proc.stdout
        assert "All systems operational" in proc.stdout


class TestShellSocketStdHelpersCompression:
    """Unit tests for compression and archiving primitives in default.sh."""

    def test_compress_and_decompress_gzip__piped_stream__roundtrips(self) -> None:
        """Verify compress_gzip and decompress_gzip roundtrip payload data through pipes."""

        proc = _run_in_std('printf "compressed payload data" | compress_gzip | decompress_gzip')
        assert proc.stdout == "compressed payload data"

    def test_compress_gzip__argument_input__compresses_data(self) -> None:
        """Verify compress_gzip accepts argument input and roundtrips with decompress_gzip."""

        proc = _run_in_std('compress_gzip "argument payload" | decompress_gzip')
        assert proc.stdout == "argument payload"

    def test_archive_dir_and_extract_archive__roundtrips_files(self, tmp_path: Path) -> None:
        """Verify archive_dir creates a valid tar.gz and extract_archive restores directory tree."""

        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "sample.txt").write_text("sample content")
        (src_dir / "nested").mkdir()
        (src_dir / "nested" / "nested.txt").write_text("nested content")

        archive_file = tmp_path / "archive.tar.gz"
        dest_dir = tmp_path / "extracted"

        # Archive to file and extract from file
        proc1 = _run_in_std(f'archive_dir "{src_dir}" "{archive_file}"')
        assert proc1.returncode == 0
        assert archive_file.exists()

        proc2 = _run_in_std(f'extract_archive "{archive_file}" "{dest_dir}"')
        assert proc2.returncode == 0
        assert (dest_dir / "sample.txt").read_text() == "sample content"
        assert (dest_dir / "nested" / "nested.txt").read_text() == "nested content"


class TestShellSocketStdHelpersInspection:
    """Unit tests for user resolution and safe filesystem discovery in default.sh."""

    def test_get_current_user__returns_non_empty_user_and_exports_current_user(self) -> None:
        """Verify get_current_user resolves the active username and CURRENT_USER is exported."""

        proc = _run_in_std('printf "%s|%s" "$(get_current_user)" "$CURRENT_USER"')

        assert proc.returncode == 0
        resolved, exported = proc.stdout.strip().split("|")
        assert resolved != ""
        assert exported == resolved

    def test_run_safe_find__custom_root_with_maxdepth__respects_depth_without_warnings(self, tmp_path: Path) -> None:
        """Verify run_safe_find hoists -maxdepth before -prune and returns matching paths cleanly."""

        shallow = tmp_path / "shallow.txt"
        nested_dir = tmp_path / "level1" / "level2"
        nested_dir.mkdir(parents=True)
        deep = nested_dir / "deep.txt"
        shallow.write_text("ok")
        deep.write_text("hidden")

        proc = _run_in_std(f'run_safe_find "{tmp_path}" -maxdepth 1 -type f')

        assert proc.returncode == 0
        assert proc.stderr == ""
        found = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        assert str(shallow) in found
        assert str(deep) not in found

    def test_store_file__enforces_0600_rejects_symlinks_and_reports_errors(self, tmp_path: Path) -> None:
        """store_file sets mode 0600, rejects symlinks, and emits stderr diagnostics on failure."""

        dest = tmp_path / "out.txt"
        ok = _run_in_std(f'printf "secret" | store_file "{dest}"')
        assert ok.returncode == 0
        assert (dest.stat().st_mode & 0o777) == 0o600

        victim = tmp_path / "victim.txt"
        victim.write_text("keep")
        link = tmp_path / "link.txt"
        link.symlink_to(victim)
        blocked = _run_in_std(f'printf "evil" | store_file "{link}"')
        assert blocked.returncode != 0
        assert "[shell_socket error]" in blocked.stderr
        assert victim.read_text() == "keep"

        missing = _run_in_std(f'printf "x" | store_file "{tmp_path / "no_such_dir" / "out.txt"}"')
        assert missing.returncode != 0
        assert "[shell_socket error]" in missing.stderr

    def test_extract_archive__blocks_tar_slip_with_and_without_python(self, tmp_path: Path) -> None:
        """extract_archive rejects '../' traversal archives both with python3 and in pure-tar fallback mode."""

        import io
        import tarfile

        outside = tmp_path / "outside"
        outside.mkdir()
        dest = tmp_path / "dest"
        dest.mkdir()
        archive = tmp_path / "evil.tar.gz"

        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            info = tarfile.TarInfo("../outside/escaped.txt")
            data = b"pwned"
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        archive.write_bytes(buf.getvalue())

        proc_py = _run_in_std(f'extract_archive "{archive}" "{dest}"')
        assert proc_py.returncode != 0
        assert not (outside / "escaped.txt").exists()

        proc_tar_only = _run_in_std(f'have() {{ [ "$1" != "python3" ] && command -v "$1" >/dev/null 2>&1; }}\nextract_archive "{archive}" "{dest}"')
        assert proc_tar_only.returncode != 0
        assert not (outside / "escaped.txt").exists()

    def test_ssh_module__uses_run_safe_find_pruning(self) -> None:
        """ssh.sh delegates root key enumeration to run_safe_find so all volatile pseudo-filesystems stay pruned."""

        ssh_module = Path(__file__).parent.parent / "src" / "declusor_shell_socket" / "assets" / "modules" / "collection" / "ssh.sh"
        script = f'. "{_std_sh_path()}"\nrun_safe_find() {{ printf "STUB_FIND:%s\\n" "$*"; }}\nfind() {{ :; }}\n. "{ssh_module}"\n'
        proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)

        assert proc.returncode == 0
        assert "STUB_FIND:/ -type f" in proc.stdout
