"""Generic extension registry and multi-tier dynamic discovery manager bases."""

import importlib.metadata
import inspect
import os
import re
import warnings
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, cast

from declusor import config, contract, util


class _EntryPointsLoader[E: type](Protocol):
    """Protocol for Python entry-point discovery callables yielding typed extensions."""

    def __call__(self, *, group: str) -> Iterable[contract.IEntryPoint[E]]: ...


class _ValidatableExtension(Protocol):
    """Structural shape shared by validated implant and transport extension classes."""

    name: str
    options_type: object
    __abstractmethods__: frozenset[str]

    @classmethod
    def capabilities(cls) -> object: ...


class ExtensionRegistry[E: type]:
    """Generic registry mapping stable extension identifiers to their extension classes."""

    _label: str = "Extension"
    _plural_label: str = "extensions"

    def __init__(self) -> None:
        """Create an empty extension registry."""

        self._extensions: dict[str, E] = {}

    def register(self, extension: E, /) -> None:
        """Register an extension class by its ``name`` attribute.

        Args:
            extension: Extension class exposing a non-empty ``name`` attribute.

        Raises:
            ValueError: If ``name`` is empty or already registered.
        """

        name = self._extract_name(extension)

        if name in self._extensions:
            raise ValueError(f"{self._label} already registered: {name}")

        self._extensions[name] = extension

    def get(self, name: str, /) -> E:
        """Retrieve a registered extension by identifier.

        Args:
            name: Registered extension identifier.

        Returns:
            Extension class bound to ``name``.

        Raises:
            KeyError: Subclasses override this with domain-specific not-found errors.
        """

        return self._extensions[name]

    def names(self) -> tuple[str, ...]:
        """Return sorted identifiers of all registered extensions."""

        return tuple(sorted(self._extensions))

    @classmethod
    def _extract_name(cls, extension: E) -> str:
        """Extract and validate a non-empty string ``name`` from ``extension``."""

        raw_name = getattr(extension, "name", "")

        if not isinstance(raw_name, str) or not raw_name.strip():
            raise ValueError(f"{cls._label} name must be a non-empty string.")

        return raw_name


class ExtensionManager[E: type](ExtensionRegistry[E]):
    """Multi-tier dynamic discovery base for autonomous Declusor extensions.

    Discovers and registers validated extensions across four tiers (later overrides earlier):
    1. Built-in repository directory.
    2. Installed Python Entry Points.
    3. User drop-in directory.
    4. Explicit CLI search directories.
    """

    _entry_point_group: str = ""
    _entry_filenames: tuple[str, ...] = ("__init__.py",)
    _module_prefix: str = "declusor_dynamic_extension"
    _base_contract: type[object] = object
    _validation_error: type[config.DeclusorException] = config.DeclusorException
    _default_dir: Path | None = None
    _user_dir: Path | None = None

    def __init__(self) -> None:
        """Initialize an empty extension manager."""

        super().__init__()

        self._sources: dict[str, str] = {}

    def validate(self, candidate: type, /) -> None:
        """Validate that ``candidate`` conforms strictly to this manager's extension contract."""

        raise NotImplementedError

    def _build_validation_error(
        self,
        message: str,
        *,
        extension_name: str | None = None,
        candidate: type | None = None,
    ) -> config.DeclusorException:
        """Build the domain-specific validation exception for this manager."""

        del extension_name, candidate
        return self._validation_error(message)

    def _validate_extension_contract(self, candidate: type, /) -> E:
        """Validate common extension class invariants shared by implants and transports."""

        if not inspect.isclass(candidate):
            raise self._build_validation_error(f"{self._label} candidate {candidate!r} must be a class.")

        if not issubclass(candidate, self._base_contract):
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} must implement {self._base_contract.__name__!r}.",
                candidate=candidate,
            )

        typed_ext = cast(type[_ValidatableExtension], candidate)
        name = getattr(candidate, "name", "")

        if not isinstance(name, str) or not name.strip():
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} must define a non-empty string 'name'.",
                candidate=candidate,
            )

        try:
            options_type = typed_ext.options_type
        except AttributeError:
            options_type = None

        if options_type is None:
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} must define 'options_type'.",
                extension_name=name,
                candidate=candidate,
            )

        if inspect.isabstract(candidate):
            abstract_methods = ", ".join(sorted(typed_ext.__abstractmethods__))
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} has unimplemented abstract methods: {abstract_methods}",
                extension_name=name,
                candidate=candidate,
            )

        try:
            typed_ext.capabilities()
        except (TypeError, ValueError) as error:
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} declared invalid capabilities: {error}",
                extension_name=name,
                candidate=candidate,
            ) from error

        return cast(E, candidate)

    def register(
        self,
        extension: E,
        /,
        *,
        source: str = "manual",
        allow_override: bool = False,
    ) -> None:
        """Validate and register an extension class with provenance tracking.

        Args:
            extension: Extension class to validate and register.
            source: Origin label for diagnostics and precedence tracking.
            allow_override: Whether an existing registration with the same name may be replaced.

        Raises:
            config.DeclusorException: If contract validation fails.
            ValueError: If the name is already registered and ``allow_override`` is False.
        """

        self.validate(extension)
        name = self._extract_name(extension)

        if name in self._extensions and not allow_override:
            existing_source = self._sources.get(name, "unknown")
            raise ValueError(f"{self._label} {name!r} already registered from {existing_source}.")

        self._extensions[name] = extension
        self._sources[name] = source

    def get_source(self, name: str, /) -> str | None:
        """Return the provenance source label recorded for ``name``."""

        return self._sources.get(name)

    def load_from_directory(
        self,
        directory: Path,
        /,
        *,
        source_label: str = "directory",
        allow_override: bool = True,
    ) -> list[str]:
        """Scan ``directory`` for extension packages and register all valid candidates."""

        if not directory.exists() or not directory.is_dir():
            return []

        try:
            entries = sorted(directory.iterdir())
        except OSError as error:
            warnings.warn(
                f"Unable to scan {self._plural_label} directory {directory}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )
            return []

        loaded_names: list[str] = []

        for item in entries:
            try:
                if not item.is_dir() or item.name.startswith((".", "_")):
                    continue

                if not os.access(item, os.R_OK | os.X_OK):
                    warnings.warn(
                        f"Unable to inspect {self._label.lower()} directory {item}: permission denied",
                        config.DeclusorWarning,
                        stacklevel=2,
                    )
                    continue

                entry_file = util.find_extension_entry(item, entry_filenames=self._entry_filenames)
            except OSError as error:
                warnings.warn(
                    f"Unable to inspect {self._label.lower()} directory {item}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

            if not entry_file:
                continue

            module_key = re.sub(r"\W+", "_", f"{source_label}_{item.name}")
            candidate = util.import_extension_from_file(
                module_key,
                entry_file,
                self._base_contract,
                module_prefix=self._module_prefix,
            )

            if candidate is None:
                continue

            try:
                typed_candidate = cast(E, candidate)
                self.register(typed_candidate, source=f"{source_label}:{item.name}", allow_override=allow_override)
                loaded_names.append(self._extract_name(typed_candidate))
            except (self._validation_error, ValueError) as error:
                warnings.warn(
                    f"Skipped {self._label.lower()} {item.name!r} from {source_label}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )

        return loaded_names

    def load_from_entry_points(
        self,
        *,
        group: str | None = None,
        allow_override: bool = True,
        entry_points_loader: _EntryPointsLoader[E] | None = None,
    ) -> list[str]:
        """Discover and register extensions exposed via Python Entry Points."""

        active_group = group if group is not None else self._entry_point_group
        loaded_names: list[str] = []

        try:
            loader = entry_points_loader or importlib.metadata.entry_points
            discovered = loader(group=active_group)
        except Exception as error:
            warnings.warn(
                f"Failed to discover entry points for group {active_group!r}: {type(error).__name__}: {error}",
                config.DeclusorWarning,
                stacklevel=2,
            )
            return []

        for entry_point in discovered:
            try:
                candidate = entry_point.load()
            except Exception as error:
                warnings.warn(
                    f"Skipped entry-point {self._label.lower()} {entry_point.name!r}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

            try:
                self.register(candidate, source=f"entry_point:{entry_point.name}", allow_override=allow_override)
                loaded_names.append(self._extract_name(candidate))
            except (self._validation_error, ValueError) as error:
                warnings.warn(
                    f"Skipped entry-point {self._label.lower()} {entry_point.name!r}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )

        return loaded_names

    def _discover_tiers(
        self,
        search_dirs: Sequence[Path] | None = None,
        /,
        *,
        enable_entry_points: bool = True,
        entry_points_loader: _EntryPointsLoader[E] | None = None,
        user_dir: Path | None = None,
    ) -> None:
        """Execute built-in, entry-point, user drop-in, and explicit CLI directory discovery."""

        if self._default_dir is not None and self._default_dir.is_dir():
            self.load_from_directory(self._default_dir, source_label="built-in", allow_override=True)

        if enable_entry_points:
            self.load_from_entry_points(allow_override=True, entry_points_loader=entry_points_loader)

        active_user_dir = user_dir if user_dir is not None else self._user_dir

        if active_user_dir is not None and active_user_dir.is_dir():
            self.load_from_directory(active_user_dir, source_label="user-dropin", allow_override=True)

        if not search_dirs:
            return

        for custom_dir in search_dirs:
            if custom_dir.is_dir():
                self.load_from_directory(custom_dir, source_label="custom-cli", allow_override=True)
            else:
                warnings.warn(
                    f"Custom {self._plural_label} directory does not exist: {custom_dir}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
