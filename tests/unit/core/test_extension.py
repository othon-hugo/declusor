"""Unit tests for the generic extension registry and multi-tier discovery base."""

import os
from pathlib import Path

import pytest

from declusor import config
from declusor.core.extension import ExtensionManager, ExtensionRegistry


class _SampleExtension:
    """Minimal sample extension class for testing registry behavior."""

    name: str = "alpha"


class _EmptyNameExtension(_SampleExtension):
    """Sample extension with blank name."""

    name: str = "  "


class _SampleRegistry(ExtensionRegistry[type[_SampleExtension]]):
    """Concrete registry subclass for unit tests."""

    _label = "Sample"
    _plural_label = "samples"


class _SampleManager(ExtensionManager[type[_SampleExtension]]):
    """Concrete manager subclass for unit tests."""

    _label = "Sample"
    _plural_label = "samples"
    _validation_error = config.ImplantValidationError

    def validate(self, candidate: type, /) -> None:
        """Validate that candidate defines a non-empty name."""

        if not getattr(candidate, "name", "").strip():
            raise config.ImplantValidationError("Sample name must be non-empty.")


class TestExtensionRegistry:
    """Verify ExtensionRegistry registration, lookup, and invariants."""

    def test_register_and_get__valid_extension__stores_and_retrieves(self) -> None:
        """Registering a valid extension stores it and returns sorted names."""

        registry = _SampleRegistry()
        registry.register(_SampleExtension)

        assert registry.get("alpha") is _SampleExtension
        assert registry.names() == ("alpha",)

    def test_register__empty_or_duplicate_name__raises_domain_errors(self) -> None:
        """Reject empty names with ValueError and duplicate registrations with ExtensionRegistrationError."""

        registry = _SampleRegistry()
        registry.register(_SampleExtension)

        with pytest.raises(ValueError, match="non-empty"):
            registry.register(_EmptyNameExtension)

        with pytest.raises(config.ExtensionRegistrationError, match="already registered"):
            registry.register(_SampleExtension)


class TestExtensionManager:
    """Verify ExtensionManager validation, provenance tracking, and missing-dir warnings."""

    def test_register__tracks_source_and_handles_override(self) -> None:
        """Track registration source and allow explicit override."""

        manager = _SampleManager()
        manager.register(_SampleExtension, source="built-in")

        assert manager.get_source("alpha") == "built-in"

        with pytest.raises(config.ExtensionRegistrationError, match="already registered"):
            manager.register(_SampleExtension, source="other")

        manager.register(_SampleExtension, source="override", allow_override=True)
        assert manager.get_source("alpha") == "override"

    def test_discover_tiers__missing_custom_directory__emits_warning(self, tmp_path: Path) -> None:
        """Emit DeclusorWarning when an explicit custom search directory does not exist."""

        manager = _SampleManager()
        missing = tmp_path / "does_not_exist"

        with pytest.warns(config.DeclusorWarning, match="does not exist"):
            manager._discover_tiers([missing], enable_entry_points=False, user_dir=tmp_path / "no_user")

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses chmod 000 permission checks")
    def test_load_from_directory__unreadable_sibling_subdirectory__warns_and_continues(self, tmp_path: Path) -> None:
        """Unreadable sibling subdirectories emit a warning instead of crashing discovery."""

        locked_dir = tmp_path / "locked_ext"
        locked_src = locked_dir / "src"
        locked_src.mkdir(parents=True)
        os.chmod(locked_dir, 0o000)

        manager = _SampleManager()

        try:
            with pytest.warns(config.DeclusorWarning):
                loaded = manager.load_from_directory(tmp_path, source_label="test")
        finally:
            os.chmod(locked_dir, 0o700)

        assert loaded == []

    def test_load_from_directory__symlink_and_world_writable_dirs__warn_and_skip(self, tmp_path: Path) -> None:
        """Reject symlinked plugin directories and world-writable plugin directories with DeclusorWarning."""

        real_dir = tmp_path / "real_ext"
        real_dir.mkdir()
        (real_dir / "implant.py").write_text("# noop", encoding="utf-8")

        scan_dir = tmp_path / "scan"
        scan_dir.mkdir()
        (scan_dir / "link_ext").symlink_to(real_dir)

        manager = _SampleManager()

        with pytest.warns(config.DeclusorWarning, match="symlink"):
            loaded_sym = manager.load_from_directory(scan_dir, source_label="test")

        assert loaded_sym == []

        if os.name == "posix" and os.geteuid() != 0:
            writable_dir = tmp_path / "writable_scan"
            writable_dir.mkdir()
            ww_plugin = writable_dir / "ww_ext"
            ww_plugin.mkdir()
            os.chmod(ww_plugin, 0o777)
            try:
                with pytest.warns(config.DeclusorWarning, match="world-writable"):
                    loaded_ww = manager.load_from_directory(writable_dir, source_label="test")
                assert loaded_ww == []
            finally:
                os.chmod(ww_plugin, 0o700)
