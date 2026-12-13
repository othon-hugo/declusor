"""Tests for the public exports of declusor.config."""

from declusor import config


class TestConfigExports:
    """Verify the canonical public configuration API."""

    def test_config_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public configuration symbol is exported and accessible."""

        expected = [
            "ChannelType",
            "CommandError",
            "CommandValidationError",
            "ConnectionClosed",
            "ConnectionError",
            "ConnectionHandshakeError",
            "ConnectionTimeoutError",
            "CoreRoute",
            "DEFAULT_BUFFER_SIZE",
            "DEFAULT_CLIENT_ACK_SEED",
            "DEFAULT_CLIPBOARD_TIMEOUT_SECONDS",
            "DEFAULT_COMPLETION_BLOCKED_EXTENSIONS",
            "DEFAULT_COMPLETION_BLOCKED_NAMES",
            "DEFAULT_CONNECTION_TIMEOUT",
            "DEFAULT_DECLUSOR_PLUGIN",
            "DEFAULT_EXECUTION_MODE",
            "DEFAULT_HMAC_KEY",
            "DEFAULT_LAUNCHER_KIND",
            "DEFAULT_LAUNCHER_OUTPUT_MODE",
            "DEFAULT_NONCE_BYTES",
            "DEFAULT_TASK_POOL_MAX_SIZE",
            "DEFAULT_TASK_WAIT_TIMEOUT_SECONDS",
            "DEFAULT_TCP_BACKLOG",
            "DEFAULT_TRANSPORT_LAYER",
            "DEFAULT_XOR_KEY",
            "DeclusorException",
            "DeclusorPlugins",
            "DeclusorWarning",
            "DuplicateRouteError",
            "ENTRY_POINT_GROUP",
            "ExecutionMode",
            "ExitCode",
            "InvalidOperation",
            "LauncherDeliveryError",
            "LauncherKind",
            "LauncherOutputMode",
            "MAX_FILE_READ_BYTES",
            "MAX_PORT",
            "MAX_TLV_FRAME_SIZE",
            "MIN_PORT",
            "OfficialRoute",
            "OperationCode",
            "PLUGINS_DIR",
            "PROJECT_DESCRIPTION",
            "PROJECT_NAME",
            "PROTECTED_ROUTES",
            "ParserError",
            "PluginError",
            "PluginNotFoundError",
            "PluginValidationError",
            "PromptError",
            "ROOT_DIR",
            "RouteCompletionMode",
            "RouterError",
            "SHELL_SHUTDOWN_TIMEOUT_SECONDS",
            "StorageError",
            "StorageValidationError",
            "TransportLayer",
            "USER_PLUGINS_DIR",
        ]

        assert sorted(config.__all__) == sorted(expected)
        for symbol in expected:
            assert symbol in dir(config), f"declusor.config is missing export: {symbol}"
            assert not symbol.startswith("_")
