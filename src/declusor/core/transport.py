"""Transport extension registry, multi-tier discovery manager, and M x N compatibility checks."""

import importlib.metadata
import inspect
import warnings
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, cast

from declusor import config, contract, util


class _TransportEntryPointsLoader(Protocol):
    """Protocol for Python entry point discovery callables returning transport extensions."""

    def __call__(self, *, group: str) -> Iterable[contract.IEntryPoint[contract.TransportExtensionType]]: ...


def check_session_compatibility(
    implant_cls: contract.ImplantExtensionType,
    transport_cls: contract.TransportExtensionType,
    /,
) -> str | None:
    """Check whether ``implant_cls`` and ``transport_cls`` can be composed in a session.

    Returns:
        Human-readable incompatibility reason, or ``None`` if compatible.
    """

    if implant_cls.supported_transports is not None and transport_cls.name not in implant_cls.supported_transports:
        allowed = ", ".join(repr(name) for name in sorted(implant_cls.supported_transports)) or "none"
        return f"Implant {implant_cls.name!r} does not support transport {transport_cls.name!r}. Supported transports: {allowed}."

    if implant_cls.target_runtime not in transport_cls.supported_target_runtimes:
        supported = ", ".join(repr(rt) for rt in sorted(transport_cls.supported_target_runtimes)) or "none"
        return (
            f"Transport {transport_cls.name!r} does not support implant {implant_cls.name!r} "
            f"(target runtime {implant_cls.target_runtime!r}). Supported runtimes: {supported}."
        )

    return None


class TransportRegistry:
    """Registry of wire transport extensions available to the application.

    Maps a stable transport identifier to its ``ITransportExtension`` class,
    preventing core layers from importing concrete transport implementations.
    """

    def __init__(self) -> None:
        """Create an empty transport registry."""

        self._transports: dict[str, contract.TransportExtensionType] = {}

    def register[T: contract.ParsedArguments](self, transport_ext: type[contract.ITransportExtension[T]], /) -> None:
        """Register a transport extension.

        Args:
            transport_ext: Transport extension class to register.

        Raises:
            ValueError: If another transport already uses the same name.
        """

        if transport_ext.name in self._transports:
            raise ValueError(f"Transport already registered: {transport_ext.name}")

        self._transports[transport_ext.name] = cast(contract.TransportExtensionType, transport_ext)

    def get(self, name: str, /) -> contract.TransportExtensionType:
        """Retrieve a registered transport extension.

        Args:
            name: Registered transport identifier.

        Returns:
            Transport extension associated with ``name``.

        Raises:
            config.TransportNotFoundError: If no transport matches ``name``.
        """

        try:
            return self._transports[name]
        except KeyError as e:
            raise config.TransportNotFoundError(name, available_transports=self.names()) from e

    def names(self) -> tuple[str, ...]:
        """Return the registered transport identifiers.

        Returns:
            Sorted tuple containing the available transport names.
        """

        return tuple(sorted(self._transports))


class TransportManager(TransportRegistry):
    """Dynamic discovery and lifecycle registry for Declusor wire transports.

    Discovers and registers transports across four tiers:
    1. **Built-in / Repository transports directory** (e.g. ``<root>/transports/``).
    2. **Python Entry Points** (``group="declusor.transports"`` via PEP 621 / pip).
    3. **Drop-in / User directories** (e.g. ``~/.declusor/transports/``).
    4. **Explicit CLI search directories** (``--transport-dir``).

    Enforces strict contract validation on candidate classes before registration,
    ensuring that malformed or non-conforming transports cannot destabilize the runtime.
    """

    def __init__(self) -> None:
        """Initialize an empty transport manager."""

        super().__init__()

        self._sources: dict[str, str] = {}

    def validate_transport(self, candidate: type, /) -> None:
        """Validate that a candidate class conforms strictly to ``ITransportExtension``.

        Args:
            candidate: Class to inspect and validate.

        Raises:
            config.TransportValidationError: If the candidate does not subclass
                ``ITransportExtension``, lacks a valid name, options_type, or
                supported_target_runtimes, or has unimplemented abstract methods.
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

        supported_runtimes = candidate.supported_target_runtimes

        if (
            not isinstance(supported_runtimes, frozenset)
            or not supported_runtimes
            or not all(isinstance(rt, str) and rt.strip() for rt in supported_runtimes)
        ):
            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} must define a non-empty frozenset of non-empty strings in 'supported_target_runtimes'.",
                transport_name=name,
                candidate=candidate,
            )

        if inspect.isabstract(candidate):
            abstract_methods = candidate.__abstractmethods__

            raise config.TransportValidationError(
                f"Transport class {candidate.__name__!r} has unimplemented abstract methods: {', '.join(sorted(abstract_methods))}",
                transport_name=name,
                candidate=candidate,
            )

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
            config.TransportValidationError: If the transport fails contract validation.
            ValueError: If the transport name is already registered and ``allow_override`` is False.
        """

        self.validate_transport(transport_ext)

        if transport_ext.name in self._transports and not allow_override:
            existing_source = self._sources.get(transport_ext.name, "unknown")
            raise ValueError(f"Transport {transport_ext.name!r} already registered from {existing_source}.")

        self._transports[transport_ext.name] = cast(contract.TransportExtensionType, transport_ext)
        self._sources[transport_ext.name] = source

    def get_source(self, name: str, /) -> str | None:
        """Return the source origin of a registered transport."""

        return self._sources.get(name)

    def load_from_directory(
        self,
        directory: Path,
        /,
        *,
        source_label: str = "directory",
        allow_override: bool = True,
    ) -> list[str]:
        """Scan a directory for transport packages and load any valid transports found.

        A valid transport folder contains an ``__init__.py`` or ``transport.py`` that defines
        one or more subclasses of ``ITransportExtension``.

        Args:
            directory: Directory containing transport subdirectories.
            source_label: Descriptive label for registered transports.
            allow_override: Whether transports loaded here may override earlier registrations.

        Returns:
            List of transport names successfully registered from this directory.
        """

        if not directory.exists() or not directory.is_dir():
            return []

        loaded_names: list[str] = []

        for item in sorted(directory.iterdir()):
            if not item.is_dir() or item.name.startswith((".", "_")):
                continue

            transport_file = util.find_extension_entry(item, entry_filenames=("__init__.py", "transport.py"))

            if not transport_file:
                continue

            transport_class = util.import_extension_from_file(
                item.name,
                transport_file,
                contract.ITransportExtension,
                module_prefix="declusor_dynamic_transport",
            )

            if transport_class is not None:
                try:
                    self.register(
                        cast(contract.TransportExtensionType, transport_class),
                        source=f"{source_label}:{item.name}",
                        allow_override=allow_override,
                    )
                    loaded_names.append(cast(contract.TransportExtensionType, transport_class).name)
                except (config.TransportValidationError, ValueError) as error:
                    warnings.warn(
                        f"Skipped transport {item.name!r} from {source_label}: {type(error).__name__}: {error}",
                        config.DeclusorWarning,
                        stacklevel=2,
                    )
                    continue

        return loaded_names

    def load_from_entry_points(
        self,
        *,
        group: str = config.TRANSPORT_ENTRY_POINT_GROUP,
        allow_override: bool = True,
        entry_points_loader: _TransportEntryPointsLoader | None = None,
    ) -> list[str]:
        """Discover and load transports registered via Python Entry Points.

        Args:
            group: Entry point group to query (default: ``declusor.transports``).
            allow_override: Whether entry-point transports may override earlier registrations.
            entry_points_loader: Optional loader callable for entry points querying.

        Returns:
            List of transport names successfully loaded from entry points.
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
                    f"Skipped entry-point transport {entry_point.name!r}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                continue

            try:
                self.register(candidate, source=f"entry_point:{entry_point.name}", allow_override=allow_override)
                loaded_names.append(candidate.name)
            except (config.TransportValidationError, ValueError) as error:
                warnings.warn(
                    f"Skipped entry-point transport {entry_point.name!r}: {type(error).__name__}: {error}",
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
        entry_points_loader: _TransportEntryPointsLoader | None = None,
        user_transports_dir: Path | None = None,
    ) -> "TransportManager":
        """Run the multi-tier transport discovery engine.

        Precedence order (later overrides earlier):
        1. Built-in repository directory (``config.TRANSPORTS_DIR``).
        2. Installed Python Entry Points (``declusor.transports``).
        3. User drop-in directory (``config.USER_TRANSPORTS_DIR``).
        4. Explicit custom search directories passed to ``search_dirs``.

        Args:
            search_dirs: Optional additional search directories (e.g. from CLI ``--transport-dir``).
            enable_entry_points: Whether to query Python entry points.
            entry_points_loader: Optional custom entry points loader.
            user_transports_dir: Optional custom user drop-in directory.

        Returns:
            The populated ``TransportManager`` instance.
        """

        if config.TRANSPORTS_DIR.exists():
            self.load_from_directory(config.TRANSPORTS_DIR, source_label="built-in", allow_override=True)

        if enable_entry_points:
            self.load_from_entry_points(allow_override=True, entry_points_loader=entry_points_loader)

        active_user_dir = user_transports_dir if user_transports_dir is not None else config.USER_TRANSPORTS_DIR
        if active_user_dir.exists():
            self.load_from_directory(active_user_dir, source_label="user-dropin", allow_override=True)

        if search_dirs:
            for custom_dir in search_dirs:
                if custom_dir.exists():
                    self.load_from_directory(custom_dir, source_label="custom-cli", allow_override=True)

        return self
