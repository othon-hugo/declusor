"""Unit tests for filesystem storage utility functions."""

import os
from pathlib import Path

import pytest

from declusor import config
from declusor.util import storage


class TestLoadFile:
    """Tests for load_file."""

    def test_load_file__existing_file__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_file reads and returns full content of an existing file."""

        target = tmp_path / "payload.bin"
        target.write_bytes(b"payload content")

        content = storage.load_file(target)

        assert content == b"payload content"

    def test_load_file__empty_file__returns_empty_bytes(self, tmp_path: Path) -> None:
        """Verify load_file returns empty bytes when reading an empty file."""

        target = tmp_path / "empty.bin"
        target.touch()

        content = storage.load_file(target)

        assert content == b""

    def test_load_file__string_filepath__returns_file_bytes(self, tmp_path: Path) -> None:
        """Verify load_file accepts string path representations."""

        target = tmp_path / "script.py"
        target.write_bytes(b"print('hello')")

        content = storage.load_file(str(target))

        assert content == b"print('hello')"

    def test_load_file__missing_file__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_file raises StorageValidationError when file does not exist."""

        missing = tmp_path / "nonexistent.bin"

        with pytest.raises(config.StorageValidationError, match="does not exist") as exc_info:
            storage.load_file(missing)

        assert exc_info.value.path == missing.resolve()

    def test_load_file__directory_path__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify load_file raises StorageValidationError when path points to a directory."""

        directory = tmp_path / "subdir"
        directory.mkdir()

        with pytest.raises(config.StorageValidationError, match="is not a file") as exc_info:
            storage.load_file(directory)

        assert exc_info.value.path == directory.resolve()

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses chmod 000 permission checks")
    def test_load_file__unreadable_file__raises_storage_validation_error_with_cause(self, tmp_path: Path) -> None:
        """Verify load_file wraps unreadable file OSError into StorageValidationError with cause."""

        target = tmp_path / "unreadable.bin"
        target.write_bytes(b"secret")
        os.chmod(target, 0)

        try:
            with pytest.raises(config.StorageValidationError, match="could not read file") as exc_info:
                storage.load_file(target)

            assert exc_info.value.path == target.resolve()
            assert isinstance(exc_info.value.__cause__, OSError)
        finally:
            os.chmod(target, 0o600)


class TestEnsureFileExists:
    """Tests for ensure_file_exists."""

    def test_ensure_file_exists__valid_file_path__returns_resolved_path(self, tmp_path: Path) -> None:
        """Verify ensure_file_exists returns the resolved Path for a valid existing file."""

        target = tmp_path / "valid.txt"
        target.write_text("ok")

        resolved = storage.ensure_file_exists(target)

        assert resolved == target.resolve()

    def test_ensure_file_exists__valid_file_str__returns_resolved_path(self, tmp_path: Path) -> None:
        """Verify ensure_file_exists accepts string representations and returns Path."""

        target = tmp_path / "valid.txt"
        target.write_text("ok")

        resolved = storage.ensure_file_exists(str(target))

        assert resolved == target.resolve()

    def test_ensure_file_exists__valid_symlink_to_file__returns_resolved_target_path(self, tmp_path: Path) -> None:
        """Verify ensure_file_exists resolves symlinks to the canonical file target."""

        target = tmp_path / "actual.txt"
        target.write_text("canonical")
        link = tmp_path / "symlink.txt"
        link.symlink_to(target)

        resolved = storage.ensure_file_exists(link)

        assert resolved == target.resolve()

    def test_ensure_file_exists__empty_string_path__raises_storage_validation_error(self) -> None:
        """Verify ensure_file_exists rejects an empty path string."""

        with pytest.raises(config.StorageValidationError, match="File path cannot be empty"):
            storage.ensure_file_exists("")

    def test_ensure_file_exists__whitespace_only_path__raises_storage_validation_error(self) -> None:
        """Verify ensure_file_exists rejects whitespace-only paths."""

        with pytest.raises(config.StorageValidationError, match="File path cannot be empty"):
            storage.ensure_file_exists("   \t\n  ")

    def test_ensure_file_exists__null_byte_in_path__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify ensure_file_exists rejects paths containing null bytes."""

        bad_path = str(tmp_path / "corrupted\x00.txt")

        with pytest.raises(config.StorageValidationError, match="File path cannot contain null bytes") as exc_info:
            storage.ensure_file_exists(bad_path)

        assert exc_info.value.path == Path(bad_path)

    def test_ensure_file_exists__nonexistent_file__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify ensure_file_exists raises StorageValidationError on nonexistent file."""

        missing = tmp_path / "missing.txt"

        with pytest.raises(config.StorageValidationError, match="does not exist") as exc_info:
            storage.ensure_file_exists(missing)

        assert exc_info.value.path == missing.resolve()

    def test_ensure_file_exists__directory_target__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify ensure_file_exists raises StorageValidationError when path is a directory."""

        directory = tmp_path / "subdir"
        directory.mkdir()

        with pytest.raises(config.StorageValidationError, match="is not a file") as exc_info:
            storage.ensure_file_exists(directory)

        assert exc_info.value.path == directory.resolve()


class TestSaveFile:
    """Tests for atomic save_file."""

    def test_save_file__valid_payload__writes_atomically_without_temp_leftovers(self, tmp_path: Path) -> None:
        """Verify save_file writes exact bytes and leaves no temporary sibling files behind."""

        target = tmp_path / "downloaded.bin"
        payload = b"\x00\x01binary-payload\xff"

        saved = storage.save_file(target, payload)

        assert saved == target.resolve()
        assert target.read_bytes() == payload
        assert list(tmp_path.iterdir()) == [target]

    def test_save_file__payload_exceeds_max_bytes__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify save_file rejects payloads exceeding max_bytes before writing."""

        target = tmp_path / "oversize.bin"

        with pytest.raises(config.StorageValidationError, match="exceeds maximum limit"):
            storage.save_file(target, b"1234567890", max_bytes=4)

        assert not target.exists()

    def test_save_file__missing_parent_directory__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify save_file rejects destinations whose parent directory does not exist."""

        target = tmp_path / "missing_dir" / "out.bin"

        with pytest.raises(config.StorageValidationError, match="parent directory"):
            storage.save_file(target, b"data")

    def test_save_file__existing_directory_target__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Verify save_file rejects destinations pointing to an existing directory."""

        directory = tmp_path / "existing_dir"
        directory.mkdir()

        with pytest.raises(config.StorageValidationError, match="is a directory"):
            storage.save_file(directory, b"data")

    def test_save_file__non_positive_max_bytes__raises_value_error(self, tmp_path: Path) -> None:
        """Verify save_file fails fast on non-positive max_bytes."""

        with pytest.raises(ValueError, match="max_bytes must be positive"):
            storage.save_file(tmp_path / "out.bin", b"data", max_bytes=0)

    def test_save_file__live_or_dangling_symlink_target__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """save_file refuses live and dangling symlinks and writes regular files with mode 0600."""

        victim = tmp_path / "victim.txt"
        victim.write_bytes(b"keep")

        live_link = tmp_path / "live.bin"
        live_link.symlink_to(victim)

        missing_target = tmp_path / "missing_target.txt"
        dangling_link = tmp_path / "dangling.bin"
        dangling_link.symlink_to(missing_target)

        with pytest.raises(config.StorageValidationError, match="symlink"):
            storage.save_file(live_link, b"overwrite")

        with pytest.raises(config.StorageValidationError, match="symlink"):
            storage.save_file(dangling_link, b"overwrite")

        assert victim.read_bytes() == b"keep"
        assert not missing_target.exists()

        regular = tmp_path / "regular.bin"
        saved = storage.save_file(regular, b"private")
        assert (saved.stat().st_mode & 0o777) == 0o600


class TestExtractFilenameAndResolveDestination:
    """Tests for extract_filename and resolve_destination_path."""

    def test_extract_filename__posix_and_windows_paths__returns_terminal_name(self) -> None:
        """extract_filename extracts basenames from both POSIX and Windows paths."""

        assert storage.extract_filename("/var/log/syslog") == "syslog"
        assert storage.extract_filename(r"C:\Users\Admin\dump.bin") == "dump.bin"
        assert storage.extract_filename("/") == ""

    def test_resolve_destination_path__none_or_directory__uses_fallback_name(self, tmp_path: Path) -> None:
        """resolve_destination_path falls back to fallback_name when destination is None or a directory."""

        resolved_default = storage.resolve_destination_path(None, fallback_name="out.bin", base_dir=tmp_path)
        assert resolved_default == (tmp_path / "out.bin").resolve()

        sub_dir = tmp_path / "downloads"
        sub_dir.mkdir()
        resolved_dir = storage.resolve_destination_path(sub_dir, fallback_name="out.bin")
        assert resolved_dir == (sub_dir / "out.bin").resolve()

    def test_resolve_destination_path__invalid_fallback_name__raises_value_error(self, tmp_path: Path) -> None:
        """resolve_destination_path raises ValueError when fallback_name is empty or traversal dot."""

        for bad in ("", ".", "..", "../evil.txt", "sub/file", r"sub\file", "a\x00b", "a\nb"):
            with pytest.raises(ValueError, match="Cannot derive a valid local filename"):
                storage.resolve_destination_path(None, fallback_name=bad, base_dir=tmp_path)

    def test_resolve_destination_path__whitespace_or_null_byte__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """Reject whitespace-only and null-byte destination paths."""

        for bad in ("   ", "out\x00.bin"):
            with pytest.raises(config.StorageValidationError):
                storage.resolve_destination_path(bad, fallback_name="fallback.bin", base_dir=tmp_path)

    def test_resolve_destination_path__directory_with_invalid_fallback__raises_value_error(self, tmp_path: Path) -> None:
        """Reject directory targets when fallback_name cannot form a filename."""

        sub_dir = tmp_path / "downloads"
        sub_dir.mkdir()

        with pytest.raises(ValueError, match="Cannot derive a valid local filename"):
            storage.resolve_destination_path(sub_dir, fallback_name="..", base_dir=tmp_path)

    def test_resolve_destination_path__symlink_file_or_fallback_collision__raises_storage_validation_error(
        self,
        tmp_path: Path,
    ) -> None:
        """resolve_destination_path rejects live, dangling, and fallback-colliding symlinks."""

        victim = tmp_path / "victim.txt"
        victim.write_bytes(b"keep")

        live_link = tmp_path / "live.bin"
        live_link.symlink_to(victim)

        dangling_link = tmp_path / "dangling.bin"
        dangling_link.symlink_to(tmp_path / "missing_target.txt")

        sub_dir = tmp_path / "downloads"
        sub_dir.mkdir()
        fallback_link = sub_dir / "archive.bin"
        fallback_link.symlink_to(victim)

        with pytest.raises(config.StorageValidationError, match="symlink"):
            storage.resolve_destination_path(live_link, fallback_name="a.bin", base_dir=tmp_path)

        with pytest.raises(config.StorageValidationError, match="symlink"):
            storage.resolve_destination_path(dangling_link, fallback_name="a.bin", base_dir=tmp_path)

        with pytest.raises(config.StorageValidationError, match="symlink"):
            storage.resolve_destination_path(sub_dir, fallback_name="archive.bin", base_dir=tmp_path)


class TestSourceLoadingAndAtomicSave:
    """Tests for resolve_source_path, load_text_file, create_parents, load_file bounds, and atomic rollback."""

    def test_resolve_source_path__existing_file__returns_resolved_path(self, tmp_path: Path) -> None:
        """resolve_source_path returns canonical resolved Path for an existing regular file."""

        src = tmp_path / "input.txt"
        src.write_bytes(b"hello")

        assert storage.resolve_source_path(src) == src.resolve()

    def test_resolve_source_path__missing_or_directory__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """resolve_source_path rejects missing paths and directories."""

        with pytest.raises(config.StorageValidationError):
            storage.resolve_source_path(tmp_path / "missing.txt")

        with pytest.raises(config.StorageValidationError):
            storage.resolve_source_path(tmp_path)

    def test_load_text_file__valid_utf8__returns_decoded_text(self, tmp_path: Path) -> None:
        """load_text_file reads and decodes UTF-8 file content."""

        src = tmp_path / "note.txt"
        src.write_text("declusor-ok", encoding="utf-8")

        assert storage.load_text_file(src) == "declusor-ok"

    def test_load_file__invalid_max_bytes_or_oversized__rejects(self, tmp_path: Path) -> None:
        """load_file rejects non-positive max_bytes and files exceeding max_bytes."""

        src = tmp_path / "big.bin"
        src.write_bytes(b"123456")

        with pytest.raises(ValueError, match="max_bytes must be positive"):
            storage.load_file(src, max_bytes=0)

        with pytest.raises(config.StorageValidationError):
            storage.load_file(src, max_bytes=4)

    def test_save_file__create_parents_true__creates_nested_directories(self, tmp_path: Path) -> None:
        """save_file creates missing parent directories when create_parents=True."""

        target = tmp_path / "a" / "b" / "out.bin"

        saved = storage.save_file(target, b"nested", create_parents=True)

        assert saved == target.resolve()
        assert target.read_bytes() == b"nested"

    def test_save_file__replace_failure__rolls_back_temp_file_and_preserves_existing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When atomic os.replace fails, no temporary file leaks and original file stays intact."""

        import os

        target = tmp_path / "existing.bin"
        target.write_bytes(b"original")

        def fail_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
            raise OSError("simulated replace failure")

        monkeypatch.setattr(os, "replace", fail_replace)

        with pytest.raises(config.StorageValidationError, match="simulated replace failure"):
            storage.save_file(target, b"replacement")

        assert target.read_bytes() == b"original"
        assert [p.name for p in tmp_path.iterdir()] == ["existing.bin"]

    def test_sanitize_storage_path__none_and_non_pathlike__raises_without_coercing(self) -> None:
        """Reject None and non-PathLike inputs directly instead of converting them to string names."""

        with pytest.raises(config.StorageValidationError, match="string or PathLike") as exc_info:
            storage.load_file(None)  # type: ignore[arg-type]

        assert exc_info.value.path is None

        with pytest.raises(config.StorageValidationError, match="string or PathLike"):
            storage.save_file(123, b"data")  # type: ignore[arg-type]

    def test_sanitize_storage_path__control_chars__preserves_error_path(self) -> None:
        """Attach offending non-empty control-char paths on StorageValidationError."""

        bad_path = "/tmp/evil\nfile.bin"

        with pytest.raises(config.StorageValidationError, match="control characters") as exc_info:
            storage.ensure_file_exists(bad_path)

        assert exc_info.value.path == Path(bad_path)

        with pytest.raises(config.StorageValidationError, match="File path cannot be empty") as empty_exc:
            storage.ensure_file_exists("   ")

        assert empty_exc.value.path is None

    def test_load_and_save_file__bool_max_bytes__raises_type_error(self, tmp_path: Path) -> None:
        """Reject bool max_bytes with TypeError instead of treating True as 1 byte."""

        src = tmp_path / "src.bin"
        src.write_bytes(b"ok")

        with pytest.raises(TypeError, match="integer"):
            storage.load_file(src, max_bytes=True)

        with pytest.raises(TypeError, match="integer"):
            storage.save_file(tmp_path / "dst.bin", b"ok", max_bytes=True)

    def test_storage_tilde_paths__expands_user_home_for_load_resolve_and_save(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Storage helpers expand leading '~' paths without creating literal '~' directories or bypassing symlink guards."""

        monkeypatch.setenv("HOME", str(tmp_path))

        sample = tmp_path / "sample.txt"
        sample.write_text("home-data", encoding="utf-8")
        downloads = tmp_path / "downloads"
        downloads.mkdir()
        other_base = tmp_path / "other"
        other_base.mkdir()

        assert storage.ensure_file_exists("~/sample.txt") == sample.resolve()
        assert storage.resolve_source_path("~/sample.txt", base_dir=other_base) == sample.resolve()
        assert storage.resolve_destination_path("~/downloads", fallback_name="out.bin") == (downloads / "out.bin").resolve()

        saved = storage.save_file("~/nested/launcher.sh", b"echo ok", create_parents=True)
        assert saved == (tmp_path / "nested" / "launcher.sh").resolve()
        assert saved.read_bytes() == b"echo ok"
        assert not (Path.cwd() / "~").exists()

        live_link = tmp_path / "live_link.bin"
        live_link.symlink_to(sample)
        with pytest.raises(config.StorageValidationError, match="symlink"):
            storage.save_file("~/live_link.bin", b"overwrite")

    def test_save_file__trailing_separator__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """save_file rejects paths ending in a directory separator."""

        with pytest.raises(config.StorageValidationError, match="directory"):
            storage.save_file(f"{tmp_path}/out/", b"data")

    def test_resolve_destination_path__nonexistent_trailing_separator__raises_storage_validation_error(self, tmp_path: Path) -> None:
        """resolve_destination_path rejects nonexistent directory paths ending with a separator."""

        with pytest.raises(config.StorageValidationError, match="does not exist"):
            storage.resolve_destination_path(f"{tmp_path}/missing_dir/", fallback_name="out.bin")

        existing = tmp_path / "existing_dir"
        existing.mkdir()
        assert storage.resolve_destination_path(f"{existing}/", fallback_name="out.bin") == (existing / "out.bin").resolve()

    def test_save_file__dotdot_parent_with_create_parents__resolves_before_mkdir(self, tmp_path: Path) -> None:
        """save_file resolves '..' before mkdir so orphan intermediate directories are never created."""

        nonexistent = tmp_path / "nonexistent"
        target = nonexistent / ".." / "out.sh"

        saved = storage.save_file(target, b"ok", create_parents=True)

        assert saved == (tmp_path / "out.sh").resolve()
        assert saved.read_bytes() == b"ok"
        assert not nonexistent.exists()
