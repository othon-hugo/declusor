"""Test double implementations adhering to domain contracts."""

from declusor.testing.doubles.application import (
    DummyApplication,
)
from declusor.testing.doubles.command import (
    DummyCommand,
)
from declusor.testing.doubles.connection import (
    DummyConnection,
)
from declusor.testing.doubles.entry_point import (
    DummyEntryPoint,
)
from declusor.testing.doubles.filestore import (
    DummyImplantFileStore,
)
from declusor.testing.doubles.implants import (
    DummyImplant,
    DummyImplantConfig,
    DummyImplantRuntime,
)
from declusor.testing.doubles.input_source import (
    DisconnectAwareInputSource,
    DummyInputSource,
    PacedInteractiveInputSource,
)
from declusor.testing.doubles.profile import (
    DummyOperationRenderer,
)
from declusor.testing.doubles.readline import (
    DummyReadlineAdapter,
)
from declusor.testing.doubles.router import (
    DummyRouter,
)
from declusor.testing.doubles.runner import (
    DummySessionRunner,
)
from declusor.testing.doubles.socket import (
    DummySocket,
)
from declusor.testing.doubles.transport import (
    DummyTransport,
    DummyTransportConfig,
    DummyTransportExtension,
    DummyTransportLayer,
    DummyTransportRuntime,
    MemoryTransport,
    MemoryTransportListener,
    create_memory_transport_pair,
)
from declusor.testing.doubles.view import (
    DummyView,
)

__all__ = [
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
