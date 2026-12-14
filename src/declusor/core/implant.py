"""Client implant registry and multi-tier dynamic discovery manager."""

import importlib.metadata
import inspect
import warnings
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, cast

from declusor import config, contract, util

from .routes import normalize_and_validate_routes


class _ImplantEntryPointsLoader(Protocol):
    """Protocol for Python entry point discovery callables returning implant extensions."""

    def __call__(self, *, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]: ...


class ImplantRegistry:
    """Registry of client implants available to the application.

    The registry maps a stable implant identifier to its extension implementation.
    It prevents the application parser and core engine from depending on concrete implants.
    """

    def __init__(self) -> None:
        """Create an empty implant registry."""

        self._implants: dict[str, contract.ImplantExtensionType] = {}

    def register[T: contract.ParsedArguments](self, implant: type[contract.IImplantExtension[T]], /) -> None:
        """Register a client implant.

        Args:
            implant: Implant class to register.

        Raises:
            ValueError: If another implant already uses the same name.
        """

        if implant.name in self._implants:
            raise ValueError(f"Implant already registered: {implant.name}")

        self._implants[implant.name] = cast(contract.ImplantExtensionType, implant)

    def get(self, name: str, /) -> contract.ImplantExtensionType:
        """Retrieve a registered client implant.

        Args:
            name: Registered implant identifier.

        Returns:
            Implant associated with ``name``.

        Raises:
            config.ImplantNotFoundError: If no implant matches ``name``.
        """

        try:
            return self._implants[name]
        except KeyError as e:
            raise config.ImplantNotFoundError(name, available_implants=self.names()) from e

    def names(self) -> tuple[str, ...]:
        """Return the registered implant identifiers.

        Returns:
            Sorted tuple containing the available implant names.
        """

        return tuple(sorted(self._implants))


class ImplantManager(ImplantRegistry):
    """Dynamic discovery and lifecycle registry for Declusor client implants.

    Discovers and registers client implants across four tiers:
    1. **Built-in / Repository implants directory** (e.g. ``<root>/implants/``).
    2. **Python Entry Points** (``group="declusor.implants"`` via PEP 621 / pip).
    3. **Drop-in / User directories** (e.g. ``~/.declusor/implants/``).
    4. **Explicit CLI search directories** (``--implant-dir``).

    Enforces strict contract validation on candidate classes before registration,
    ensuring that malformed or non-conforming implants cannot destabilize the runtime.
    """

    def __init__(self) -> None:
        """Initialize an empty implant manager."""

        super().__init__()

        self._sources: dict[str, str] = {}

    def validate_implant(self, candidate: type, /) -> None:
        """Validate that a candidate class conforms strictly to ``IImplantExtension``.

        Args:
            candidate: Class to inspect and validate.

        Raises:
            config.ImplantValidationError: If the candidate does not subclass ``IImplantExtension``,
                lacks a valid name or target_runtime, has unimplemented abstract methods, or
                declares invalid launcher kinds, transports, or routes.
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

        target_runtime = candidate.target_runtime

        if not isinstance(target_runtime, str) or not target_runtime.strip():
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must define a non-empty string 'target_runtime'.",
                implant_name=name,
                candidate=candidate,
            )

        if not hasattr(candidate, "options_type") or candidate.options_type is None:
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must define 'options_type'.",
                implant_name=name,
                candidate=candidate,
            )

        if inspect.isabstract(candidate):
            abstract_methods = candidate.__abstractmethods__

            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} has unimplemented abstract methods: {', '.join(sorted(abstract_methods))}",
                implant_name=name,
                candidate=candidate,
            )

        supported_kinds = candidate.supported_launcher_kinds

        if not isinstance(supported_kinds, frozenset) or not supported_kinds or not all(isinstance(k, config.LauncherKind) for k in supported_kinds):
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must define a non-empty frozenset of LauncherKind in 'supported_launcher_kinds'.",
                implant_name=name,
                candidate=candidate,
            )

        supported_transports = candidate.supported_transports

        if supported_transports is not None and (
            not isinstance(supported_transports, frozenset) or not all(isinstance(t, str) and t.strip() for t in supported_transports)
        ):
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} must define 'supported_transports' as None or a frozenset of non-empty strings.",
                implant_name=name,
                candidate=candidate,
            )

        normalize_and_validate_routes(candidate.routes, owner_label=f"Implant class {candidate.__name__!r}")

        try:
            candidate.capabilities()
        except (TypeError, ValueError) as error:
            raise config.ImplantValidationError(
                f"Implant class {candidate.__name__!r} declared invalid capabilities: {error}",
                implant_name=name,
                candidate=candidate,
            ) from error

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
            config.ImplantValidationError: If the implant fails contract validation.
            ValueError: If the implant name is already registered and ``allow_override`` is False.
        """

        self.validate_implant(implant)

        if implant.name in self._implants and not allow_override:
            existing_source = self._sources.get(implant.name, "unknown")
            raise ValueError(f"Client implant {implant.name!r} already registered from {existing_source}.")

        self._implants[implant.name] = cast(contract.ImplantExtensionType, implant)
        self._sources[implant.name] = source

    def get_source(self, name: str, /) -> str | None:
        """Return the source origin of a registered implant."""

        return self._sources.get(name)

    def load_from_directory(
        self,
        directory: Path,
        /,
        *,
        source_label: str = "directory",
        allow_override: bool = True,
    ) -> list[str]:
        """Scan a directory for implant packages and load any valid implants found.

        A valid implant folder contains an ``__init__.py`` or ``implant.py`` that defines
        one or more subclasses of ``IImplantExtension``.

        Args:
            directory: Directory containing implant subdirectories.
            source_label: Descriptive label for registered implants.
            allow_override: Whether implants loaded here may override earlier registrations.

        Returns:
            List of implant names successfully registered from this directory.
        """

        if not directory.exists() or not directory.is_dir():
            return []

        loaded_names: list[str] = []

        for item in sorted(directory.iterdir()):
            if not item.is_dir() or item.name.startswith((".", "_")):
                continue

            implant_file = util.find_extension_entry(item, entry_filenames=("__init__.py", "implant.py"))

            if not implant_file:
                continue

            implant_class = util.import_extension_from_file(
                item.name,
                implant_file,
                contract.IImplantExtension,
                module_prefix="declusor_dynamic_implant",
            )

            if implant_class is not None:
                try:
                    self.register(
                        cast(contract.ImplantExtensionType, implant_class),
                        source=f"{source_label}:{item.name}",
                        allow_override=allow_override,
                    )
                    loaded_names.append(cast(contract.ImplantExtensionType, implant_class).name)
                except (config.ImplantValidationError, ValueError) as error:
                    warnings.warn(
                        f"Skipped implant {item.name!r} from {source_label}: {type(error).__name__}: {error}",
                        config.DeclusorWarning,
                        stacklevel=2,
                    )
                    continue

        return loaded_names

    def load_from_entry_points(
        self,
        *,
        group: str = config.IMPLANT_ENTRY_POINT_GROUP,
        allow_override: bool = True,
        entry_points_loader: _ImplantEntryPointsLoader | None = None,
    ) -> list[str]:
        """Discover and load client implants registered via Python Entry Points.

        Args:
            group: Entry point group to query (default: ``declusor.implants``).
            allow_override: Whether entry-point implants may override earlier registrations.
            entry_points_loader: Optional loader callable for entry points querying.

        Returns:
            List of implant names successfully loaded from entry points.
        """

        loaded_names: list[str] = []

        try:
            loader = entry_points_loader or importlib.metadata.entry_points
            discovered = loader(group=group)
        except Exception as error:
            warnings.warn(
                f"Failed to discover entry points for group {group!r}: {type(error).__name__}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )
            return []

        for entry_point in discovered:
            try:
                candidate = entry_point.load()
            except Exception as error:
                warnings.warn(
                    f"Skipped entry-point implant {entry_point.name!r}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

            try:
                self.register(candidate, source=f"entry_point:{entry_point.name}", allow_override=allow_override)
                loaded_names.append(candidate.name)
            except (config.ImplantValidationError, ValueError) as error:
                warnings.warn(
                    f"Skipped entry-point implant {entry_point.name!r}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

        return loaded_names

    def discover(
        self,
        search_dirs: Sequence[Path] | None = None,
        /,
        *,
        enable_entry_points: bool = True,
        entry_points_loader: _ImplantEntryPointsLoader | None = None,
        user_implants_dir: Path | None = None,
    ) -> "ImplantManager":
        """Run the multi-tier implant discovery engine.

        Precedence order (later overrides earlier):
        1. Built-in repository directory (``config.IMPLANTS_DIR``).
        2. Installed Python Entry Points (``declusor.implants``).
        3. User drop-in directory (``config.USER_IMPLANTS_DIR``).
        4. Explicit custom search directories passed to ``search_dirs``.

        Args:
            search_dirs: Optional additional search directories (e.g. from CLI ``--implant-dir``).
            enable_entry_points: Whether to query Python entry points.
            entry_points_loader: Optional custom entry points loader.
            user_implants_dir: Optional custom user drop-in directory.

        Returns:
            The populated ``ImplantManager`` instance.
        """

        if config.IMPLANTS_DIR.exists():
            self.load_from_directory(config.IMPLANTS_DIR, source_label="built-in", allow_override=True)

        if enable_entry_points:
            self.load_from_entry_points(allow_override=True, entry_points_loader=entry_points_loader)

        active_user_dir = user_implants_dir if user_implants_dir is not None else config.USER_IMPLANTS_DIR
        if active_user_dir.exists():
            self.load_from_directory(active_user_dir, source_label="user-dropin", allow_override=True)

        if search_dirs:
            for custom_dir in search_dirs:
                if custom_dir.exists():
                    self.load_from_directory(custom_dir, source_label="custom-cli", allow_override=True)

        return self
