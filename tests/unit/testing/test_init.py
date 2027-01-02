"""Unit tests verifying declusor.testing public exports and __all__ mappings."""

import declusor
from declusor import testing


class TestTestingExports:
    """Verify package exports and public symbol accessibility in declusor.testing."""

    def test_all_attribute_accessibility(self) -> None:
        """Ensure every symbol declared in __all__ is accessible on the module."""

        for symbol in testing.__all__:
            assert symbol in dir(testing), f"Symbol {symbol!r} in __all__ is missing from declusor.testing"

    def test_all_completeness(self) -> None:
        """Verify __all__ is sorted and contains expected public exports."""

        expected = [
            "DisconnectAwareInputSource",
            "DummyApplication",
            "DummyCommand",
            "DummyConnection",
            "DummyEntryPoint",
            "DummyImplant",
            "DummyImplantConfig",
            "DummyImplantFileStore",
            "DummyImplantRuntime",
            "DummyInputSource",
            "DummyOperationRenderer",
            "DummyReadlineAdapter",
            "DummyRouter",
            "DummySessionRunner",
            "DummySocket",
            "DummyTransport",
            "DummyTransportConfig",
            "DummyTransportExtension",
            "DummyTransportLayer",
            "DummyTransportRuntime",
            "DummyView",
            "ImplantConformanceTestSuite",
            "InteractiveShellTestSuite",
            "MemoryTransport",
            "MemoryTransportListener",
            "PacedInteractiveInputSource",
            "TransportConformanceTestSuite",
            "assert_bash_connector_roundtrip",
            "assert_conforms_to_implant",
            "assert_conforms_to_transport",
            "assert_python_connector_roundtrip",
            "create_dummy_controller_request",
            "create_dummy_filesystem",
            "create_dummy_implant_config",
            "create_dummy_session_config",
            "create_dummy_transport_config",
            "create_implant_filesystem",
            "create_memory_transport_pair",
            "create_test_session",
            "make_dummy_implant",
            "make_dummy_transport",
            "pytest_plugin",
        ]
        assert sorted(testing.__all__) == sorted(expected)
        assert len(testing.__all__) == len(expected)

    def test_reexports_identity(self) -> None:
        """Verify re-exported types and functions match their origin implementations."""

        from declusor.testing.conformance import ImplantConformanceTestSuite, TransportConformanceTestSuite
        from declusor.testing.doubles.connection import DummyConnection
        from declusor.testing.doubles.readline import DummyReadlineAdapter
        from declusor.testing.doubles.transport import DummyTransport, MemoryTransport, MemoryTransportListener
        from declusor.testing.doubles.view import DummyView
        from declusor.testing.factories import create_test_session

        assert testing.ImplantConformanceTestSuite is ImplantConformanceTestSuite
        assert testing.TransportConformanceTestSuite is TransportConformanceTestSuite
        assert testing.DummyConnection is DummyConnection
        assert testing.DummyReadlineAdapter is DummyReadlineAdapter
        assert testing.DummyTransport is DummyTransport
        assert testing.MemoryTransport is MemoryTransport
        assert testing.MemoryTransportListener is MemoryTransportListener
        assert testing.DummyView is DummyView
        assert testing.create_test_session is create_test_session


class TestRootExports:
    """Verify the canonical package-level namespace."""

    def test_declusor_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared root package symbol is exported and accessible."""

        expected = [
            "app",
            "command",
            "config",
            "contract",
            "controller",
            "core",
            "main",
            "presentation",
            "sdk",
            "testing",
            "transport",
            "util",
        ]

        assert sorted(declusor.__all__) == sorted(expected)
        assert len(declusor.__all__) == 12
        for symbol in expected:
            assert hasattr(declusor, symbol), f"declusor is missing export: {symbol}"


class TestTestingDoublesExports:
    """Verify the public test-double namespace."""

    def test_testing_doubles_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared doubles symbol is exported and accessible."""

        expected = [
            "DisconnectAwareInputSource",
            "DummyApplication",
            "DummyCommand",
            "DummyConnection",
            "DummyEntryPoint",
            "DummyImplant",
            "DummyImplantConfig",
            "DummyImplantFileStore",
            "DummyImplantRuntime",
            "DummyInputSource",
            "DummyOperationRenderer",
            "DummyReadlineAdapter",
            "DummyRouter",
            "DummySessionRunner",
            "DummySocket",
            "DummyTransport",
            "DummyTransportConfig",
            "DummyTransportExtension",
            "DummyTransportLayer",
            "DummyTransportRuntime",
            "DummyView",
            "MemoryTransport",
            "MemoryTransportListener",
            "PacedInteractiveInputSource",
            "create_memory_transport_pair",
        ]

        assert sorted(testing.doubles.__all__) == sorted(expected)
        assert len(testing.doubles.__all__) == len(expected)
        for symbol in expected:
            assert symbol in dir(testing.doubles), f"declusor.testing.doubles is missing export: {symbol}"
