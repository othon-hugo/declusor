"""Testing package exposing test doubles, factories, and conformance suites."""

from . import (
    pytest_plugin,
)
from .conformance import (
    InteractiveShellTestSuite,
    PluginConformanceTestSuite,
    assert_conforms_to_client_plugin,
)
from .doubles import (
    DisconnectAwareInputSource,
    DummyApplication,
    DummyCommand,
    DummyConfig,
    DummyConnection,
    DummyInputSource,
    DummyOperationRenderer,
    DummyPlugin,
    DummyPluginFileStore,
    DummyPluginRuntime,
    DummyReadlineAdapter,
    DummyRouter,
    DummySessionRunner,
    DummySocket,
    DummyTransport,
    DummyView,
    MemoryTransport,
    MemoryTransportListener,
    PacedInteractiveInputSource,
    create_memory_transport_pair,
)
from .factories import (
    create_dummy_controller_request,
    create_dummy_filesystem,
    create_dummy_plugin_config,
    create_test_session,
)

__all__ = [
    "DisconnectAwareInputSource",
    "DummyApplication",
    "DummyCommand",
    "DummyConfig",
    "DummyConnection",
    "DummyInputSource",
    "DummyOperationRenderer",
    "DummyPlugin",
    "DummyPluginFileStore",
    "DummyPluginRuntime",
    "DummyReadlineAdapter",
    "DummyRouter",
    "DummySessionRunner",
    "DummySocket",
    "DummyTransport",
    "DummyView",
    "InteractiveShellTestSuite",
    "MemoryTransport",
    "MemoryTransportListener",
    "PacedInteractiveInputSource",
    "PluginConformanceTestSuite",
    "assert_conforms_to_client_plugin",
    "create_dummy_controller_request",
    "create_dummy_filesystem",
    "create_dummy_plugin_config",
    "create_memory_transport_pair",
    "create_test_session",
    "pytest_plugin",
]
