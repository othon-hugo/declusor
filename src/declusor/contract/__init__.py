"""Domain contract package defining interfaces and abstract lifecycle protocols."""

from declusor.config import (
    ConnectionClosed,
    ConnectionError,
    ConnectionHandshakeError,
    ConnectionTimeoutError,
    InvalidOperation,
)

from .command import (
    ICommand,
)
from .compatibility import (
    CompatibilityReport,
    ImplantCapabilities,
    TargetRuntimeId,
    TransportCapabilities,
)
from .connection import (
    ConnectionState,
    IConnection,
)
from .controller import (
    ArgumentDefinitions,
    Controller,
    ControllerAction,
    ControllerArguments,
    ControllerResult,
    IControllerRequest,
)
from .entry_point import (
    IEntryPoint,
)
from .implant import (
    IImplantExtension,
    IImplantProcessor,
    IImplantRuntime,
    ImplantConfig,
    ImplantExtensionType,
    ImplantFilesystem,
    LauncherDelivery,
)
from .input_source import (
    IInputSource,
    IReadlineAdapter,
)
from .parser import (
    IArgumentParser,
    ParsedArguments,
)
from .renderer import (
    IOperationRenderer,
)
from .router import (
    IRouter,
    RouteHelp,
    RouteRegistration,
    RouteTable,
)
from .session import (
    ISessionRunner,
    SessionConfig,
    SessionContext,
    SessionMetadata,
)
from .transport import (
    ISocket,
    ITransport,
    ITransportExtension,
    ITransportLayer,
    ITransportListener,
    ITransportRuntime,
    TransportConfig,
    TransportExtensionType,
)
from .view import (
    IView,
)

__all__ = [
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
