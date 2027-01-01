"""Transport extension registry and multi-tier dynamic discovery manager."""

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, cast

from declusor import config, contract

from .extension import ExtensionManager, ExtensionRegistry

if TYPE_CHECKING:
    from .extension import _EntryPointsLoader


class TransportRegistry(ExtensionRegistry[contract.TransportExtensionType]):
    """Registry of wire transport extensions available to the application."""

    _label = "Transport"
    _plural_label = "transports"

    def register[T: contract.ParsedArguments](self, transport_ext: type[contract.ITransportExtension[T]], /) -> None:
        """Validate and register a transport extension class.

        Args:
            transport_ext: Transport extension class to validate and register.

        Raises:
            config.TransportValidationError: If contract validation fails.
            config.ExtensionRegistrationError: If the name is already registered.
        """

        TransportManager().validate_transport(transport_ext)
        super().register(cast(contract.TransportExtensionType, transport_ext))

    def get(self, name: str, /) -> contract.TransportExtensionType:
        """Retrieve a registered transport extension.

        Args:
            name: Registered transport identifier.

        Returns:
            Transport extension class associated with ``name``.

        Raises:
            config.TransportNotFoundError: If no transport matches ``name``.
        """

        try:
            return super().get(name)
        except KeyError as error:
            raise config.TransportNotFoundError(name, available_transports=self.names()) from error


class TransportManager(ExtensionManager[contract.TransportExtensionType], TransportRegistry):
    """Dynamic discovery and lifecycle registry for Declusor wire transports.

    Discovers and registers transports across four tiers:
    1. **Built-in / Repository transports directory** (e.g. ``<root>/plugins/transports/``).
    2. **Python Entry Points** (``group="declusor.transports"`` via PEP 621 / pip).
    3. **Drop-in / User directories** (e.g. ``~/.declusor/transports/``).
    4. **Explicit CLI search directories** (``--transport-dir``).
    """

    _entry_point_group = config.TRANSPORT_ENTRY_POINT_GROUP
    _entry_filenames = ("__init__.py", "transport.py")
    _module_prefix = "declusor_dynamic_transport"
    _base_contract = contract.ITransportExtension
    _capabilities_type = contract.TransportCapabilities
    _required_classmethods = (
        "capabilities",
        "configure_parser",
        "extract_options",
        "validate",
        "build_config",
        "build_runtime",
    )
    _validation_error = config.TransportValidationError
    _default_dir = config.TRANSPORTS_DIR
    _user_dir = config.USER_TRANSPORTS_DIR

    def _build_validation_error(
        self,
        message: str,
        *,
        extension_name: str | None = None,
        candidate: type | None = None,
    ) -> config.TransportValidationError:
        """Build a ``TransportValidationError`` carrying transport metadata context."""

        return config.TransportValidationError(
            message,
            transport_name=extension_name,
            candidate=candidate,
        )

    def validate(self, candidate: type, /) -> None:
        """Delegate to ``validate_transport`` for contract validation."""

        self.validate_transport(candidate)

    def validate_transport(self, candidate: type, /) -> None:
        """Validate that a candidate class conforms strictly to ``ITransportExtension``.

        Args:
            candidate: Class to inspect and validate.

        Raises:
            config.TransportValidationError: If any transport contract invariant is violated.
        """

        self._validate_extension_contract(candidate)

    def register[T: contract.ParsedArguments](
        self,
        transport_ext: type[contract.ITransportExtension[T]],
        /,
        *,
        source: str = "manual",
        allow_override: bool = False,
    ) -> None:
        """Register a validated transport extension.

        Args:
            transport_ext: Transport extension class to register.
            source: Origin identifier for debugging and precedence tracking.
            allow_override: If True, replace an existing transport with the same name.

        Raises:
            config.TransportValidationError: If contract validation fails.
            ValueError: If already registered and ``allow_override`` is False.
        """

        ExtensionManager.register(
            self,
            cast(contract.TransportExtensionType, transport_ext),
            source=source,
            allow_override=allow_override,
        )

    def discover(
        self,
        search_dirs: Sequence[Path] | None = None,
        /,
        *,
        enable_entry_points: bool = True,
        entry_points_loader: "_EntryPointsLoader[contract.TransportExtensionType] | None" = None,
        user_transports_dir: Path | None = None,
    ) -> "TransportManager":
        """Run the multi-tier transport discovery engine and return ``self``."""

        self._discover_tiers(
            search_dirs,
            enable_entry_points=enable_entry_points,
            entry_points_loader=entry_points_loader,
            user_dir=user_transports_dir,
        )

        return self
