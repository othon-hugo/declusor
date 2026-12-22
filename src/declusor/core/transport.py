"""Transport extension registry and multi-tier dynamic discovery manager."""

import inspect
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, cast

from declusor import config, contract

from .extension import ExtensionManager, ExtensionRegistry


class _TransportEntryPointsLoader(Protocol):
    """Protocol for Python entry point discovery callables returning transport extensions."""

    def __call__(self, *, group: str) -> Iterable[contract.IEntryPoint[contract.TransportExtensionType]]: ...


class TransportRegistry(ExtensionRegistry[contract.TransportExtensionType]):
    """Registry of wire transport extensions available to the application."""

    _label = "Transport"
    _plural_label = "transports"

    def register[T: contract.ParsedArguments](self, transport_ext: type[contract.ITransportExtension[T]], /) -> None:
        """Register a transport extension class.

        Args:
            transport_ext: Transport extension class to register.

        Raises:
            ValueError: If the name is empty or already registered.
        """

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
    _validation_error = config.TransportValidationError
    _default_dir = config.TRANSPORTS_DIR
    _user_dir = config.USER_TRANSPORTS_DIR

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

        if not inspect.isclass(candidate):
            raise config.TransportValidationError(f"Transport candidate {candidate!r} must be a class.")

        if not issubclass(candidate, contract.ITransportExtension):
            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} must implement 'ITransportExtension'.",
                candidate=candidate,
            )

        name = candidate.name

        if not isinstance(name, str) or not name.strip():
            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} must define a non-empty string 'name'.",
                candidate=candidate,
            )

        if not hasattr(candidate, "options_type") or candidate.options_type is None:
            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} must define 'options_type'.",
                transport_name=name,
                candidate=candidate,
            )

        if inspect.isabstract(candidate):
            abstract_methods = ", ".join(sorted(candidate.__abstractmethods__))
            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} has unimplemented abstract methods: {abstract_methods}",
                transport_name=name,
                candidate=candidate,
            )

        try:
            candidate.capabilities()
        except (TypeError, ValueError) as error:
            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} declared invalid capabilities: {error}",
                transport_name=name,
                candidate=candidate,
            ) from error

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

    def load_from_entry_points(
        self,
        *,
        group: str | None = None,
        allow_override: bool = True,
        entry_points_loader: _TransportEntryPointsLoader | None = None,
    ) -> list[str]:
        """Discover and load transports registered via Python Entry Points."""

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
        entry_points_loader: _TransportEntryPointsLoader | None = None,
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
