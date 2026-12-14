"""Tests for the public exports of declusor.contract."""

from declusor import contract


class TestContractExports:
    """Verify the canonical public contract API."""

    def test_contract_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public contract symbol is exported and accessible."""

        expected = [
            "ArgumentDefinitions",
            "CompatibilityReport",
            "ConnectionClosed",
            "ConnectionError",
            "ConnectionHandshakeError",
            "ConnectionState",
            "ConnectionTimeoutError",
            "Controller",
            "ControllerAction",
            "ControllerArguments",
            "ControllerResult",
            "IArgumentParser",
            "ICommand",
            "IConnection",
            "IControllerRequest",
            "IEntryPoint",
            "IImplantExtension",
            "IImplantProcessor",
            "IImplantRuntime",
            "IInputSource",
            "InvalidOperation",
            "IOperationRenderer",
            "IReadlineAdapter",
            "IRouter",
            "ISessionRunner",
            "ISocket",
            "ITransport",
            "ITransportExtension",
            "ITransportLayer",
            "ITransportListener",
            "ITransportRuntime",
            "IView",
            "ImplantCapabilities",
            "ImplantConfig",
            "ImplantExtensionType",
            "ImplantFilesystem",
            "LauncherDelivery",
            "ParsedArguments",
            "RouteHelp",
            "RouteRegistration",
            "RouteTable",
            "SessionConfig",
            "SessionContext",
            "SessionMetadata",
            "TargetRuntimeId",
            "TransportCapabilities",
            "TransportConfig",
            "TransportExtensionType",
        ]

        assert sorted(contract.__all__) == sorted(expected)
        assert len(contract.__all__) == len(expected)

        for symbol in expected:
            assert symbol in dir(contract), f"declusor.contract is missing export: {symbol}"
            assert not symbol.startswith("_")
