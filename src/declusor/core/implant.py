"""Client implant registry and multi-tier dynamic discovery manager."""

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, cast

from declusor import config, contract

from .extension import ExtensionManager, ExtensionRegistry
from .routes import normalize_and_validate_routes

if TYPE_CHECKING:
    from .extension import _EntryPointsLoader


class ImplantRegistry(ExtensionRegistry[contract.ImplantExtensionType]):
    """Registry of client implants available to the application."""

    _label = "Implant"
    _plural_label = "implants"

    def register[T: contract.ParsedArguments](self, implant: type[contract.IImplantExtension[T]], /) -> None:
        """Validate and register a client implant class.

        Args:
            implant: Implant class to validate and register.

        Raises:
            config.ImplantValidationError: If contract validation fails.
            config.ExtensionRegistrationError: If the name is already registered.
        """

        ImplantManager().validate_implant(implant)
        super().register(cast(contract.ImplantExtensionType, implant))

    def get(self, name: str, /) -> contract.ImplantExtensionType:
        """Retrieve a registered client implant.

        Args:
            name: Registered implant identifier.

        Returns:
            Implant class associated with ``name``.

        Raises:
            config.ImplantNotFoundError: If no implant matches ``name``.
        """

        try:
            return super().get(name)
        except KeyError as error:
            raise config.ImplantNotFoundError(name, available_implants=self.names()) from error


class ImplantManager(ExtensionManager[contract.ImplantExtensionType], ImplantRegistry):
    """Dynamic discovery and lifecycle registry for Declusor client implants.

    Discovers and registers client implants across four tiers:
    1. **Built-in / Repository implants directory** (e.g. ``<root>/plugins/implants/``).
    2. **Python Entry Points** (``group="declusor.implants"`` via PEP 621 / pip).
    3. **Drop-in / User directories** (e.g. ``~/.declusor/implants/``).
    4. **Explicit CLI search directories** (``--implant-dir``).
    """

    _entry_point_group = config.IMPLANT_ENTRY_POINT_GROUP
    _entry_filenames = ("__init__.py", "implant.py")
    _module_prefix = "declusor_dynamic_implant"
    _base_contract = contract.IImplantExtension
    _capabilities_type = contract.ImplantCapabilities
    _required_classmethods = (
        "capabilities",
        "configure_parser",
        "extract_options",
        "validate",
        "build_config",
        "build_runtime",
    )
    _validation_error = config.ImplantValidationError
    _default_dir = config.IMPLANTS_DIR
    _user_dir = config.USER_IMPLANTS_DIR

    def _build_validation_error(
        self,
        message: str,
        *,
        extension_name: str | None = None,
        candidate: type | None = None,
    ) -> config.ImplantValidationError:
        """Build an ``ImplantValidationError`` carrying implant metadata context."""

        return config.ImplantValidationError(
            message,
            implant_name=extension_name,
            candidate=candidate,
        )

    def validate(self, candidate: type, /) -> None:
        """Delegate to ``validate_implant`` for contract validation."""

        self.validate_implant(candidate)

    def validate_implant(self, candidate: type, /) -> None:
        """Validate that a candidate class conforms strictly to ``IImplantExtension``.

        Args:
            candidate: Class to inspect and validate.

        Raises:
            config.ImplantValidationError: If any implant contract invariant is violated.
        """

        implant_cls = self._validate_extension_contract(candidate)
        normalize_and_validate_routes(implant_cls.routes, owner_label=f"Implant class {implant_cls.__name__!r}")

    def register[T: contract.ParsedArguments](
        self,
        implant: type[contract.IImplantExtension[T]],
        /,
        *,
        source: str = "manual",
        allow_override: bool = False,
    ) -> None:
        """Register a validated client implant.

        Args:
            implant: Implant class to register.
            source: Origin identifier for debugging and precedence tracking.
            allow_override: If True, replace an existing implant with the same name.

        Raises:
            config.ImplantValidationError: If contract validation fails.
            ValueError: If already registered and ``allow_override`` is False.
        """

        ExtensionManager.register(
            self,
            cast(contract.ImplantExtensionType, implant),
            source=source,
            allow_override=allow_override,
        )

    def discover(
        self,
        search_dirs: Sequence[Path] | None = None,
        /,
        *,
        enable_entry_points: bool = True,
        entry_points_loader: "_EntryPointsLoader[contract.ImplantExtensionType] | None" = None,
        user_implants_dir: Path | None = None,
    ) -> "ImplantManager":
        """Run the multi-tier implant discovery engine and return ``self``."""

        self._discover_tiers(
            search_dirs,
            enable_entry_points=enable_entry_points,
            entry_points_loader=entry_points_loader,
            user_dir=user_implants_dir,
        )

        return self
