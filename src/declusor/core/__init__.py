"""Core infrastructure package providing application runtime, routing, parsing, and registries."""

from declusor.config import (
    DuplicateRouteError,
    LauncherDeliveryError,
    ParserError,
    PluginError,
    PluginNotFoundError,
    PluginValidationError,
    RouterError,
)

from .application import (
    Application,
)
from .launcher import (
    LauncherRenderer,
)
from .parser import (
    DeclusorNamespace,
    DeclusorParser,
)
from .plugin import (
    PluginManager,
    PluginRegistry,
)
from .plugin_support import (
    AssetProcessor,
    BaseOperationRenderer,
    decode_staged_payload,
    validate_plugin_launchers,
)
from .router import (
    Router,
)
from .routes import (
    EXIT_ROUTE,
    OFFICIAL_ROUTES,
    create_help_route,
    normalize_and_validate_routes,
)

__all__ = [
    "Application",
    "AssetProcessor",
    "BaseOperationRenderer",
    "DeclusorNamespace",
    "DeclusorParser",
    "DuplicateRouteError",
    "EXIT_ROUTE",
    "LauncherDeliveryError",
    "LauncherRenderer",
    "OFFICIAL_ROUTES",
    "ParserError",
    "PluginError",
    "PluginManager",
    "PluginNotFoundError",
    "PluginRegistry",
    "PluginValidationError",
    "Router",
    "RouterError",
    "create_help_route",
    "decode_staged_payload",
    "normalize_and_validate_routes",
    "validate_plugin_launchers",
]
