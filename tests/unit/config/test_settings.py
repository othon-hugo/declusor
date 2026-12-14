"""Unit tests for framework settings and global constants."""

from pathlib import Path

from declusor import config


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


class TestProtocolSettings:
    """Tests for protocol, handshake, and cryptography constants."""

    def test_settings__default_client_ack_seed__matches_expected_bytes(self) -> None:
        """Verify DEFAULT_CLIENT_ACK_SEED matches the standard byte sequence."""

        assert config.DEFAULT_CLIENT_ACK_SEED == b"declusor"

    def test_settings__default_xor_key__is_non_empty_bytes(self) -> None:
        """Verify DEFAULT_XOR_KEY is a non-empty byte sequence."""

        assert config.DEFAULT_XOR_KEY == b"declusor"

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

    def test_settings__default_declusor_implant_and_transport__match_expected_defaults(self) -> None:
        """Verify DEFAULT_DECLUSOR_IMPLANT defaults to SHELL_SOCKET and TRANSPORT to TCP."""

        assert config.DEFAULT_DECLUSOR_IMPLANT == config.DeclusorImplants.SHELL_SOCKET
        assert config.DEFAULT_DECLUSOR_TRANSPORT == config.DeclusorTransports.TCP

    def test_settings__default_execution_mode__is_cli(self) -> None:
        """Verify DEFAULT_EXECUTION_MODE defaults to CLI."""

        assert config.DEFAULT_EXECUTION_MODE == config.ExecutionMode.CLI

    def test_settings__default_launcher_output_mode__is_terminal(self) -> None:
        """Verify DEFAULT_LAUNCHER_OUTPUT_MODE defaults to TERMINAL."""

        assert config.DEFAULT_LAUNCHER_OUTPUT_MODE == config.LauncherOutputMode.TERMINAL

    def test_settings__default_launcher_kind__is_staged(self) -> None:
        """Verify DEFAULT_LAUNCHER_KIND defaults to STAGED."""

        assert config.DEFAULT_LAUNCHER_KIND == config.LauncherKind.STAGED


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
