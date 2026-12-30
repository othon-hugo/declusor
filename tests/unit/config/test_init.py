"""Tests for the public exports of declusor.config."""

from declusor import config


class TestConfigExports:
    """Verify the canonical public configuration API."""

    def test_config_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public configuration symbol is exported and accessible."""

        expected = [
            "CONTRACT_API_VERSION",
            "ChannelType",
            "CommandError",
            "CommandValidationError",
            "ConnectionClosed",
            "ConnectionError",
            "ConnectionHandshakeError",
            "ConnectionTimeoutError",
            "ContractVersionMismatchError",
            "CoreRoute",
            "DEFAULT_BUFFER_SIZE",
            "DEFAULT_CLIPBOARD_TIMEOUT_SECONDS",
            "DEFAULT_COMPLETION_BLOCKED_EXTENSIONS",
            "DEFAULT_COMPLETION_BLOCKED_NAMES",
            "DEFAULT_CONNECTION_TIMEOUT",
            "DEFAULT_EXECUTION_MODE",
            "DEFAULT_LAUNCHER_KIND",
            "DEFAULT_LAUNCHER_OUTPUT_MODE",
            "DEFAULT_NONCE_BYTES",
            "DEFAULT_TASK_POOL_MAX_SIZE",
            "DEFAULT_TASK_WAIT_TIMEOUT_SECONDS",
            "DEFAULT_TCP_BACKLOG",
            "DEFAULT_TRANSPORT_FRAME_SIZE",
            "DeclusorException",
            "DeclusorWarning",
            "DuplicateRouteError",
            "ExecutionMode",
            "ExitCode",
            "ExtensionRegistrationError",
            "IMPLANT_ENTRY_POINT_GROUP",
            "IMPLANTS_DIR",
            "ImplantError",
            "ImplantNotFoundError",
            "ImplantValidationError",
            "IncompatibleSessionError",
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
            "PREFERRED_DEFAULT_IMPLANT",
            "PREFERRED_DEFAULT_TRANSPORT",
            "PROJECT_DESCRIPTION",
            "PROJECT_NAME",
            "PROTECTED_ROUTES",
            "ParserError",
            "PromptError",
            "ROOT_DIR",
            "RouteCompletionMode",
            "RouterError",
            "SHELL_SHUTDOWN_TIMEOUT_SECONDS",
            "StorageError",
            "StorageValidationError",
            "TRANSPORT_ENTRY_POINT_GROUP",
            "TRANSPORTS_DIR",
            "TargetRuntime",
            "TransportError",
            "TransportNotFoundError",
            "TransportValidationError",
            "USER_IMPLANTS_DIR",
            "USER_TRANSPORTS_DIR",
            "WILDCARD_BIND_HOSTS",
        ]

        assert sorted(config.__all__) == sorted(expected)
        for symbol in expected:
            assert symbol in dir(config), f"declusor.config is missing export: {symbol}"
            assert not symbol.startswith("_")
