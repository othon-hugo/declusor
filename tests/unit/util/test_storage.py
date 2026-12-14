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

        for bad in ("", ".", ".."):
            with pytest.raises(ValueError, match="Cannot derive a valid local filename"):
                storage.resolve_destination_path(None, fallback_name=bad, base_dir=tmp_path)
