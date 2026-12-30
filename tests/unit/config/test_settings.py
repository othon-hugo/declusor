"""Unit tests for framework settings and global constants."""

from pathlib import Path

from declusor import config
from declusor.config import settings


class TestProjectMetadataSettings:
    """Tests for project metadata constants."""

    def test_settings__project_name__matches_expected_string(self) -> None:
        """Verify PROJECT_NAME matches the framework name."""

        assert config.PROJECT_NAME == "declusor"

    def test_settings__project_description__matches_expected_string(self) -> None:
        """Verify PROJECT_DESCRIPTION provides the standard framework description."""

        assert config.PROJECT_DESCRIPTION == "A fast, modular, and extensible reverse-shell framework and payload delivery handler."


class TestPathSettings:
    """Tests for directory and path resolution constants."""

    def test_settings__root_dir__is_absolute_and_contains_project_markers(self) -> None:
        """Verify ROOT_DIR is an absolute resolved directory pointing to repository root."""

        assert isinstance(config.ROOT_DIR, Path)
        assert config.ROOT_DIR.is_absolute()
        assert (config.ROOT_DIR / "pyproject.toml").exists()

    def test_settings__implants_and_transports_dirs__are_children_of_root_dir(self) -> None:
        """Verify IMPLANTS_DIR and TRANSPORTS_DIR resolve under repository plugins root."""

        assert (config.ROOT_DIR / "plugins" / "implants").resolve() == config.IMPLANTS_DIR
        assert (config.ROOT_DIR / "plugins" / "transports").resolve() == config.TRANSPORTS_DIR

    def test_settings__user_extension_dirs__are_children_of_home_declusor_dir(self) -> None:
        """Verify USER_IMPLANTS_DIR and USER_TRANSPORTS_DIR resolve under ~/.declusor."""

        assert (Path.home() / ".declusor" / "implants").resolve() == config.USER_IMPLANTS_DIR
        assert (Path.home() / ".declusor" / "transports").resolve() == config.USER_TRANSPORTS_DIR

    def test_resolve_repo_root__repo_markers_present_and_site_packages_layout(self, tmp_path: Path) -> None:
        """Return repo root when checkout markers exist and None for wheel site-packages layouts."""

        repo = tmp_path / "repo"
        module_file = repo / "src" / "declusor" / "config" / "settings.py"
        module_file.parent.mkdir(parents=True)
        module_file.write_text("", encoding="utf-8")
        (repo / "pyproject.toml").write_text("", encoding="utf-8")
        (repo / "src" / "declusor" / "__init__.py").write_text("", encoding="utf-8")
        (repo / "plugins").mkdir()

        assert settings._resolve_repo_root(module_file) == repo.resolve()

        wheel_file = tmp_path / "venv" / "lib" / "python3.12" / "site-packages" / "declusor" / "config" / "settings.py"
        wheel_file.parent.mkdir(parents=True)
        wheel_file.write_text("", encoding="utf-8")

        assert settings._resolve_repo_root(wheel_file) is None

    def test_resolve_optional_user_dir__handles_unresolvable_home(self, tmp_path: Path) -> None:
        """Return ~/.declusor when home resolves and None when home lookup raises RuntimeError or OSError."""

        assert settings._resolve_optional_user_dir(lambda: tmp_path) == (tmp_path / ".declusor").resolve()

        def _missing_home() -> Path:
            raise RuntimeError("Could not determine home directory")

        def _os_error_home() -> Path:
            raise OSError("permission denied")

        assert settings._resolve_optional_user_dir(_missing_home) is None
        assert settings._resolve_optional_user_dir(_os_error_home) is None


class TestProtocolSettings:
    """Tests for protocol, handshake, and cryptography constants."""

    def test_settings__removed_hardcoded_secret_and_plugin_constants__are_absent(self) -> None:
        """Ensure hardcoded keys, ACK seed, and concrete plugin enums are removed from config."""

        for removed in (
            "DEFAULT_XOR_KEY",
            "DEFAULT_HMAC_KEY",
            "DEFAULT_CLIENT_ACK_SEED",
            "DEFAULT_DECLUSOR_IMPLANT",
            "DEFAULT_DECLUSOR_TRANSPORT",
            "DeclusorImplants",
            "DeclusorTransports",
        ):
            assert not hasattr(config, removed), f"config.{removed} should have been removed."

    def test_settings__contract_api_and_frame_limits__match_expected_values(self) -> None:
        """Verify contract ABI version, TLV/transport frame sizes, and wildcard bind hosts."""

        assert config.CONTRACT_API_VERSION == 1
        assert config.MAX_TLV_FRAME_SIZE == 96 * 1024 * 1024
        assert config.DEFAULT_TRANSPORT_FRAME_SIZE == 64 * 1024
        assert config.WILDCARD_BIND_HOSTS == frozenset({"0.0.0.0", "::", "0:0:0:0:0:0:0:0"})

    def test_settings__network_buffers__declare_expected_sizes(self) -> None:
        """Verify default buffer and backlog sizes."""

        assert config.DEFAULT_BUFFER_SIZE == 4096
        assert config.DEFAULT_TCP_BACKLOG == 128

    def test_settings__protected_routes__contains_help_and_exit(self) -> None:
        """Verify PROTECTED_ROUTES matches the reserved CoreRoute values."""

        assert config.PROTECTED_ROUTES == frozenset({"help", "exit", "clear"})


class TestDefaultModeSettings:
    """Tests for default mode and plugin configuration constants."""

    def test_settings__entry_point_groups__match_implant_and_transport_groups(self) -> None:
        """Verify entry point groups identify declusor.implants and declusor.transports."""

        assert config.IMPLANT_ENTRY_POINT_GROUP == "declusor.implants"
        assert config.TRANSPORT_ENTRY_POINT_GROUP == "declusor.transports"

    def test_settings__preferred_default_implant_and_transport__match_expected_defaults(self) -> None:
        """Verify preferred defaults identify shell_socket and tcp as plain strings."""

        assert config.PREFERRED_DEFAULT_IMPLANT == "shell_socket"
        assert config.PREFERRED_DEFAULT_TRANSPORT == "tcp"

    def test_settings__default_execution_mode__is_cli(self) -> None:
        """Verify DEFAULT_EXECUTION_MODE defaults to CLI."""

        assert config.DEFAULT_EXECUTION_MODE == config.ExecutionMode.CLI

    def test_settings__default_launcher_output_mode__is_terminal(self) -> None:
        """Verify DEFAULT_LAUNCHER_OUTPUT_MODE defaults to TERMINAL."""

        assert config.DEFAULT_LAUNCHER_OUTPUT_MODE == config.LauncherOutputMode.TERMINAL

    def test_settings__default_launcher_kind__is_stageless(self) -> None:
        """Verify DEFAULT_LAUNCHER_KIND defaults to STAGELESS."""

        assert config.DEFAULT_LAUNCHER_KIND == config.LauncherKind.STAGELESS


class TestCompletionSettings:
    """Tests for interactive autocomplete filter constants."""

    def test_settings__default_completion_blocked_names__contains_expected_cache_and_env_dirs(self) -> None:
        """Verify DEFAULT_COMPLETION_BLOCKED_NAMES includes common cache, venv, and VCS names."""

        expected = {
            "__pycache__",
            ".git",
            ".pytest_cache",
            ".mypy_cache",
            ".ruff_cache",
            ".venv",
            "venv",
            ".env",
            ".idea",
            ".vscode",
            ".tox",
            ".coverage",
            ".DS_Store",
        }
        assert isinstance(config.DEFAULT_COMPLETION_BLOCKED_NAMES, frozenset)
        assert expected.issubset(config.DEFAULT_COMPLETION_BLOCKED_NAMES)

    def test_settings__default_completion_blocked_extensions__contains_expected_extensions(self) -> None:
        """Verify DEFAULT_COMPLETION_BLOCKED_EXTENSIONS includes compiled bytecode and swap extensions."""

        expected = {
            ".pyc",
            ".pyo",
            ".pyd",
            ".swp",
            ".swo",
            ".bak",
            "~",
        }
        assert isinstance(config.DEFAULT_COMPLETION_BLOCKED_EXTENSIONS, frozenset)
        assert expected.issubset(config.DEFAULT_COMPLETION_BLOCKED_EXTENSIONS)
