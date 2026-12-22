"""Client implant registry and multi-tier dynamic discovery manager."""

import inspect
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, cast

from declusor import config, contract

from .extension import ExtensionManager, ExtensionRegistry
from .routes import normalize_and_validate_routes


class _ImplantEntryPointsLoader(Protocol):
    """Protocol for Python entry point discovery callables returning implant extensions."""

    def __call__(self, *, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]: ...


class ImplantRegistry(ExtensionRegistry[contract.ImplantExtensionType]):
    """Registry of client implants available to the application."""

    _label = "Implant"
    _plural_label = "implants"

    def register[T: contract.ParsedArguments](self, implant: type[contract.IImplantExtension[T]], /) -> None:
        """Register a client implant class.

        Args:
            implant: Implant class to register.

        Raises:
            ValueError: If the name is empty or already registered.
        """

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
    _validation_error = config.ImplantValidationError
    _default_dir = config.IMPLANTS_DIR
    _user_dir = config.USER_IMPLANTS_DIR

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

        if not inspect.isclass(candidate):
            raise config.ImplantValidationError(f"Implant candidate {candidate!r} must be a class.")

        if not issubclass(candidate, contract.IImplantExtension):
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must implement 'IImplantExtension'.",
                candidate=candidate,
            )

        name = candidate.name

        if not isinstance(name, str) or not name.strip():
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must define a non-empty string 'name'.",
                candidate=candidate,
            )

        if not hasattr(candidate, "options_type") or candidate.options_type is None:
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must define 'options_type'.",
                implant_name=name,
                candidate=candidate,
            )

        if inspect.isabstract(candidate):
            abstract_methods = ", ".join(sorted(candidate.__abstractmethods__))
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} has unimplemented abstract methods: {abstract_methods}",
                implant_name=name,
                candidate=candidate,
            )

        try:
            candidate.capabilities()
        except (TypeError, ValueError) as error:
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} declared invalid capabilities: {error}",
                implant_name=name,
                candidate=candidate,
            ) from error

        normalize_and_validate_routes(candidate.routes, owner_label=f"Implant class {candidate.__name__!r}")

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

    def load_from_entry_points(
        self,
        *,
        group: str | None = None,
        allow_override: bool = True,
        entry_points_loader: _ImplantEntryPointsLoader | None = None,
    ) -> list[str]:
        """Discover and load client implants registered via Python Entry Points."""

        return super().load_from_entry_points(
            group=group,
            allow_override=allow_override,
            entry_points_loader=entry_points_loader,
        )

    def discover(
        self,
        search_dirs: Sequence[Path] | None = None,
        /,
        *,
        enable_entry_points: bool = True,
        entry_points_loader: _ImplantEntryPointsLoader | None = None,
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
