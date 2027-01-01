"""Extension discovery, layout detection, and dynamic module loading utilities."""

import importlib.util
import inspect
import sys
import threading
import warnings
from collections.abc import Iterator, MutableMapping, MutableSequence
from pathlib import Path
from types import ModuleType

from declusor import config

__all__ = [
    "find_extension_entry",
    "import_extension_from_file",
    "iter_extension_entries",
]

_IMPORT_LOCK = threading.Lock()


def iter_extension_entries(
    extension_dir: Path,
    /,
    *,
    entry_filenames: tuple[str, ...] = ("__init__.py", "implant.py", "transport.py"),
) -> Iterator[Path]:
    """Yield deduplicated, non-symlink Python entry files contained inside ``extension_dir``.

    Supports both src-layout packages (``<extension_dir>/src/<package>/``) and
    flat directory layouts (``<extension_dir>/``). Candidates that are symlinks
    or resolve outside ``extension_dir`` are skipped.

    Args:
        extension_dir: Root directory of the candidate extension.
        entry_filenames: Candidate entry filenames to probe in priority order.

    Yields:
        Existing, non-symlink entry file paths contained within ``extension_dir``.
    """

    try:
        resolved_root = extension_dir.resolve()
    except OSError:
        return

    seen: set[Path] = set()

    for candidate in _iter_extension_candidates(extension_dir, entry_filenames):
        try:
            if candidate.is_symlink() or not candidate.is_file():
                continue

            resolved_candidate = candidate.resolve()

            if not resolved_candidate.is_relative_to(resolved_root) or resolved_candidate in seen:
                continue
        except OSError:
            continue

        seen.add(resolved_candidate)
        yield candidate


def find_extension_entry(
    extension_dir: Path,
    /,
    *,
    entry_filenames: tuple[str, ...] = ("__init__.py", "implant.py", "transport.py"),
) -> Path | None:
    """Locate the first safe Python entry file for an extension directory.

    Args:
        extension_dir: Root directory of the candidate extension.
        entry_filenames: Candidate entry filenames to probe in priority order.

    Returns:
        Path to the first matching entry file, or None if not found.
    """

    return next(iter_extension_entries(extension_dir, entry_filenames=entry_filenames), None)


def _iter_extension_candidates(extension_dir: Path, entry_filenames: tuple[str, ...]) -> Iterator[Path]:
    """Yield candidate entry paths in src-layout priority order followed by flat layout."""

    for filename in entry_filenames:
        yield extension_dir / "src" / extension_dir.name / filename

    src_dir = extension_dir / "src"

    try:
        is_src_dir = src_dir.is_dir()
        src_children = sorted(src_dir.iterdir()) if is_src_dir else []
    except OSError:
        src_children = []

    for child in src_children:
        try:
            if not child.is_dir() or child.name.startswith((".", "_")):
                continue
        except OSError:
            continue

        for filename in entry_filenames:
            yield child / filename

    for filename in entry_filenames:
        yield extension_dir / filename


def import_extension_from_file(
    module_name: str,
    file_path: Path,
    expected_type: type[object],
    /,
    *,
    module_prefix: str = "declusor_dynamic_extension",
    module_search_path: MutableSequence[str] | None = None,
    module_registry: MutableMapping[str, ModuleType] | None = None,
) -> type[object] | None:
    """Dynamically import a module or package from file and extract a subclass of ``expected_type``.

    On successful extraction, the loaded module stays registered in
    ``module_registry`` so returned classes retain valid ``__module__`` lookup
    for ``typing.get_type_hints()`` and ``inspect``. On failure, all synthetic
    module entries added during the import attempt are rolled back.

    Args:
        module_name: Unique suffix identifier for the loaded module.
        file_path: Path to the target Python file (or package ``__init__.py``).
        expected_type: Base class that the target class must subclass.
        module_prefix: Prefix for the synthetic dynamic module name.
        module_search_path: Import search path to use while loading. Defaults to ``sys.path``.
        module_registry: Module registry to use while loading. Defaults to ``sys.modules``.

    Returns:
        First subclass of ``expected_type`` found in the module, or None on failure.
    """

    full_module_name = f"{module_prefix}_{module_name}"
    search_locations = [str(file_path.parent)] if file_path.name == "__init__.py" else None
    active_search_path = module_search_path if module_search_path is not None else sys.path
    active_module_registry = module_registry if module_registry is not None else sys.modules

    with _IMPORT_LOCK:
        added_sys_path: str | None = None

        if file_path.parent.parent.name == "src":
            src_path = str(file_path.parent.parent)

            if src_path not in active_search_path:
                active_search_path.insert(0, src_path)
                added_sys_path = src_path

        previous_module = active_module_registry.get(full_module_name)
        pre_existing_modules = set(active_module_registry.keys())
        loaded_ok = False

        try:
            module = _load_candidate_module(
                full_module_name=full_module_name,
                file_path=file_path,
                search_locations=search_locations,
                registry=active_module_registry,
            )

            if module is None:
                return None

            subclass = _find_extension_subclass(
                module,
                full_module_name=full_module_name,
                package_dir=file_path.parent,
                expected_type=expected_type,
                registry=active_module_registry,
            )

            if subclass is not None:
                loaded_ok = True
                return subclass
        finally:
            if added_sys_path is not None and added_sys_path in active_search_path:
                active_search_path.remove(added_sys_path)

            if not loaded_ok:
                _rollback_module_entries(
                    active_module_registry,
                    full_module_name,
                    previous_module,
                    pre_existing_modules=pre_existing_modules,
                )

    return None


def _load_candidate_module(
    *,
    full_module_name: str,
    file_path: Path,
    search_locations: list[str] | None,
    registry: MutableMapping[str, ModuleType],
) -> ModuleType | None:
    """Create and execute a dynamic module spec, warning and returning None on failure."""

    try:
        spec = importlib.util.spec_from_file_location(
            full_module_name,
            file_path,
            submodule_search_locations=search_locations,
        )

        if not spec or not spec.loader:
            return None

        module = importlib.util.module_from_spec(spec)
        registry[full_module_name] = module
        spec.loader.exec_module(module)
        return module
    except (Exception, SystemExit) as error:
        warnings.warn(
            f"Failed to import extension candidate {file_path}: {type(error).__name__}: {error}",
            config.DeclusorWarning,
            stacklevel=3,
        )
        return None


def _find_extension_subclass(
    module: ModuleType,
    *,
    full_module_name: str,
    package_dir: Path,
    expected_type: type[object],
    registry: MutableMapping[str, ModuleType],
) -> type[object] | None:
    """Return the first concrete subclass of ``expected_type`` owned by the loaded extension package."""

    try:
        resolved_pkg_dir = package_dir.resolve()
    except OSError:
        resolved_pkg_dir = package_dir

    for _, obj in inspect.getmembers(module, inspect.isclass):
        if obj is expected_type or not issubclass(obj, expected_type) or inspect.isabstract(obj):
            continue

        if _is_module_owned_by_extension(
            obj.__module__,
            full_module_name=full_module_name,
            resolved_pkg_dir=resolved_pkg_dir,
            registry=registry,
        ):
            return obj

    return None


def _is_module_owned_by_extension(
    module_name: str,
    *,
    full_module_name: str,
    resolved_pkg_dir: Path,
    registry: MutableMapping[str, ModuleType],
) -> bool:
    """Return True when ``module_name`` belongs to the synthetic module or resides inside ``resolved_pkg_dir``."""

    if module_name == full_module_name or module_name.startswith(f"{full_module_name}."):
        return True

    defining_module = registry.get(module_name)
    module_file = defining_module.__file__ if defining_module is not None else None

    if not module_file:
        return False

    try:
        return Path(module_file).resolve().is_relative_to(resolved_pkg_dir)
    except OSError:
        return False


def _rollback_module_entries(
    registry: MutableMapping[str, ModuleType],
    full_module_name: str,
    previous_module: ModuleType | None,
    *,
    pre_existing_modules: set[str],
) -> None:
    """Remove only module entries introduced during the failed import and restore the target slot."""

    new_keys = [name for name in registry if name not in pre_existing_modules]

    for key in new_keys:
        registry.pop(key, None)

    if previous_module is None:
        registry.pop(full_module_name, None)
    else:
        registry[full_module_name] = previous_module
