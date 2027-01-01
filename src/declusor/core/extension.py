"""Generic extension registry and multi-tier dynamic discovery manager bases."""

import importlib.metadata
import inspect
import os
import re
import stat
import warnings
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, Self, cast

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


def _lookup_class_attr(candidate: type, attr: str, /) -> tuple[bool, object]:
    """Look up ``attr`` across ``candidate``'s MRO dictionaries without calling ``getattr``."""

    for base in inspect.getmro(candidate):
        if attr in base.__dict__:
            return True, base.__dict__[attr]

    return False, None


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
            ValueError: If ``name`` is empty or contains surrounding whitespace.
            config.ExtensionRegistrationError: If ``name`` is already registered.
        """

        name = self._extract_name(extension)

        if name in self._extensions:
            raise config.ExtensionRegistrationError(
                f"{self._label} already registered: {name}",
                extension_name=name,
            )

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
        """Extract and validate a non-empty, untrimmed-free string ``name`` from ``extension``."""

        found, raw_name = _lookup_class_attr(extension, "name") if inspect.isclass(extension) else (False, None)

        if not found or not isinstance(raw_name, str) or not raw_name.strip():
            raise ValueError(f"{cls._label} name must be a non-empty string.")

        if raw_name != raw_name.strip():
            raise ValueError(f"{cls._label} name {raw_name!r} cannot have leading or trailing whitespace.")

        return raw_name


class ExtensionManager[E: type](ExtensionRegistry[E]):
    """Multi-tier dynamic discovery base for autonomous Declusor extensions.

    Discovers and registers validated extensions across four tiers (later overrides earlier,
    except manual registrations which are preserved):
    1. Built-in repository directory.
    2. Installed Python Entry Points.
    3. User drop-in directory.
    4. Explicit CLI search directories.
    """

    _entry_point_group: str = ""
    _entry_filenames: tuple[str, ...] = ("__init__.py",)
    _module_prefix: str = "declusor_dynamic_extension"
    _base_contract: type[object] = object
    _capabilities_type: type[object] = object
    _required_classmethods: tuple[str, ...] = ("capabilities", "configure_parser", "extract_options")
    _validation_error: type[config.DeclusorException] = config.DeclusorException
    _default_dir: Path | None = None
    _user_dir: Path | None = None

    def __init__(self) -> None:
        """Initialize an empty extension manager."""

        super().__init__()

        self._sources: dict[str, str] = {}

    def copy(self) -> Self:
        """Return a shallow clone of this manager preserving registered extensions and provenance."""

        clone = type(self)()
        clone._extensions = dict(self._extensions)
        clone._sources = dict(self._sources)

        return clone

    def sync_from(self, other: Self, /) -> None:
        """Replace this manager's registrations and provenance with a snapshot from ``other``."""

        self._extensions = dict(other._extensions)
        self._sources = dict(other._sources)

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

        found_name, raw_name = _lookup_class_attr(candidate, "name")

        if not found_name or not isinstance(raw_name, str) or not raw_name.strip():
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} must define a non-empty string 'name'.",
                candidate=candidate,
            )

        if raw_name != raw_name.strip():
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} name {raw_name!r} cannot have leading or trailing whitespace.",
                extension_name=raw_name.strip(),
                candidate=candidate,
            )

        name = raw_name

        found_version, declared_version = _lookup_class_attr(candidate, "contract_api_version")

        if (
            not found_version
            or isinstance(declared_version, bool)
            or not isinstance(declared_version, int)
            or declared_version != config.CONTRACT_API_VERSION
        ):
            raise config.ContractVersionMismatchError(
                extension_name=name,
                declared_version=declared_version,
                expected_version=config.CONTRACT_API_VERSION,
            )

        found_options, options_type = _lookup_class_attr(candidate, "options_type")

        if not found_options or not inspect.isclass(options_type) or not issubclass(options_type, dict):
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} must define 'options_type' as a TypedDict class.",
                extension_name=name,
                candidate=candidate,
            )

        typed_ext = cast(type[_ValidatableExtension], candidate)

        if inspect.isabstract(candidate):
            abstract_methods = ", ".join(sorted(typed_ext.__abstractmethods__))
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} has unimplemented abstract methods: {abstract_methods}",
                extension_name=name,
                candidate=candidate,
            )

        for method_name in self._required_classmethods:
            found_method, descriptor = _lookup_class_attr(candidate, method_name)

            if not found_method or not isinstance(descriptor, classmethod) or not callable(descriptor.__func__):
                raise self._build_validation_error(
                    f"{self._label} class {candidate.__name__!r} must define {method_name!r} as a classmethod.",
                    extension_name=name,
                    candidate=candidate,
                )

        try:
            caps = typed_ext.capabilities()
        except (Exception, SystemExit) as error:
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} declared invalid capabilities: {error}",
                extension_name=name,
                candidate=candidate,
            ) from error

        if not isinstance(caps, self._capabilities_type):
            raise self._build_validation_error(
                f"{self._label} class {candidate.__name__!r} capabilities() must return {self._capabilities_type.__name__}, "
                f"got {type(caps).__name__}.",
                extension_name=name,
                candidate=candidate,
            )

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
            config.ExtensionRegistrationError: If the name is already registered and ``allow_override`` is False.
        """

        self.validate(extension)
        name = self._extract_name(extension)

        if name in self._extensions and not allow_override:
            existing_source = self._sources.get(name, "unknown")
            raise config.ExtensionRegistrationError(
                f"{self._label} {name!r} already registered from {existing_source}.",
                extension_name=name,
            )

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
        preserve_manual: bool = False,
    ) -> list[str]:
        """Scan ``directory`` for extension packages and register all valid candidates."""

        if not directory.exists() or not directory.is_dir():
            return []

        if self._is_unsafe_search_root(directory):
            warnings.warn(
                f"Skipped world-writable {self._plural_label} directory {directory}",
                config.DeclusorWarning,
                stacklevel=2,
            )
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
        seen_in_tier: set[str] = set()

        for item in entries:
            try:
                if item.is_symlink():
                    warnings.warn(
                        f"Skipped symlinked {self._label.lower()} directory {item}",
                        config.DeclusorWarning,
                        stacklevel=2,
                    )
                    continue

                if not item.is_dir() or item.name.startswith((".", "_")):
                    continue

                if self._is_world_writable_posix(item):
                    warnings.warn(
                        f"Skipped world-writable {self._label.lower()} directory {item}",
                        config.DeclusorWarning,
                        stacklevel=2,
                    )
                    continue

                if not os.access(item, os.R_OK | os.X_OK):
                    warnings.warn(
                        f"Unable to inspect {self._label.lower()} directory {item}: permission denied",
                        config.DeclusorWarning,
                        stacklevel=2,
                    )
                    continue

                entry_files = list(util.iter_extension_entries(item, entry_filenames=self._entry_filenames))
            except OSError as error:
                warnings.warn(
                    f"Unable to inspect {self._label.lower()} directory {item}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

            if not entry_files:
                continue

            candidate = self._import_first_candidate(item, entry_files, source_label=source_label)

            if candidate is None:
                continue

            registered_name = self._register_discovered_candidate(
                candidate,
                source=f"{source_label}:{item.name}",
                origin_label=f"{self._label.lower()} {item.name!r} from {source_label}",
                allow_override=allow_override,
                preserve_manual=preserve_manual,
                seen_in_tier=seen_in_tier,
            )

            if registered_name is not None:
                loaded_names.append(registered_name)

        return loaded_names

    def load_from_entry_points(
        self,
        *,
        group: str | None = None,
        allow_override: bool = True,
        preserve_manual: bool = False,
        entry_points_loader: _EntryPointsLoader[E] | None = None,
    ) -> list[str]:
        """Discover and register extensions exposed via Python Entry Points."""

        active_group = group if group is not None else self._entry_point_group
        loaded_names: list[str] = []
        seen_in_tier: set[str] = set()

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
            except (Exception, SystemExit) as error:
                warnings.warn(
                    f"Skipped entry-point {self._label.lower()} {entry_point.name!r}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

            registered_name = self._register_discovered_candidate(
                candidate,
                source=f"entry_point:{entry_point.name}",
                origin_label=f"entry-point {self._label.lower()} {entry_point.name!r}",
                allow_override=allow_override,
                preserve_manual=preserve_manual,
                seen_in_tier=seen_in_tier,
            )

            if registered_name is not None:
                loaded_names.append(registered_name)

        return loaded_names

    def _import_first_candidate(
        self,
        item: Path,
        entry_files: Sequence[Path],
        /,
        *,
        source_label: str,
    ) -> E | None:
        """Probe discovered entry files for ``item`` until one yields a concrete extension class."""

        clean_stem = re.sub(r"\W+", "_", f"{source_label}_{item.name}")

        for entry_file in entry_files:
            path_digest = util.hash_sha256(str(entry_file.resolve()).encode("utf-8")).hex()[:12]
            module_key = f"{clean_stem}_{path_digest}"
            candidate = util.import_extension_from_file(
                module_key,
                entry_file,
                self._base_contract,
                module_prefix=self._module_prefix,
            )

            if candidate is not None:
                return cast(E, candidate)

        return None

    def _register_discovered_candidate(
        self,
        candidate: E,
        /,
        *,
        source: str,
        origin_label: str,
        allow_override: bool,
        preserve_manual: bool,
        seen_in_tier: set[str],
    ) -> str | None:
        """Validate and register one discovered candidate while preventing intra-tier shadowing."""

        try:
            self.validate(candidate)
            name = self._extract_name(candidate)

            if name in seen_in_tier:
                warnings.warn(
                    f"Duplicate {self._label.lower()} {name!r} in same discovery tier; skipped {origin_label}.",
                    config.DeclusorWarning,
                    stacklevel=3,
                )
                return None

            if preserve_manual and self._sources.get(name) == "manual":
                seen_in_tier.add(name)
                return None

            self.register(candidate, source=source, allow_override=allow_override)
            seen_in_tier.add(name)
            return name
        except (Exception, SystemExit) as error:
            warnings.warn(
                f"Skipped {origin_label}: {type(error).__name__}: {error}",
                config.DeclusorWarning,
                stacklevel=3,
            )
            return None

    @staticmethod
    def _is_world_writable_posix(path: Path, /) -> bool:
        """Return True on POSIX when ``path`` grants world write permission."""

        if os.name != "posix":
            return False

        return bool(path.stat().st_mode & stat.S_IWOTH)

    @staticmethod
    def _is_unsafe_search_root(path: Path, /) -> bool:
        """Return True on POSIX when a search root is world-writable without the sticky bit."""

        if os.name != "posix":
            return False

        try:
            mode = path.stat().st_mode
        except OSError:
            return False

        return bool((mode & stat.S_IWOTH) and not (mode & stat.S_ISVTX))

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
            self.load_from_directory(self._default_dir, source_label="built-in", allow_override=True, preserve_manual=True)

        if enable_entry_points:
            self.load_from_entry_points(allow_override=True, preserve_manual=True, entry_points_loader=entry_points_loader)

        active_user_dir = user_dir if user_dir is not None else self._user_dir

        if active_user_dir is not None and active_user_dir.is_dir():
            self.load_from_directory(active_user_dir, source_label="user-dropin", allow_override=True, preserve_manual=True)

        if not search_dirs:
            return

        for custom_dir in search_dirs:
            if custom_dir.is_dir():
                self.load_from_directory(custom_dir, source_label="custom-cli", allow_override=True, preserve_manual=True)
            else:
                warnings.warn(
                    f"Custom {self._plural_label} directory does not exist: {custom_dir}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
