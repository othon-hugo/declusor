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
]

_IMPORT_LOCK = threading.Lock()


def find_extension_entry(
    extension_dir: Path,
    /,
    *,
    entry_filenames: tuple[str, ...] = ("__init__.py", "implant.py", "transport.py"),
) -> Path | None:
    """Locate the Python entry file for an extension directory.

    Supports both standard src-layout packages (``<extension_dir>/src/<package>/``)
    and flat directory layouts (``<extension_dir>/``).

    Args:
        extension_dir: Root directory of the candidate extension.
        entry_filenames: Candidate entry filenames to probe in priority order.

    Returns:
        Path to the first matching entry file, or None if not found.
    """

    for candidate in _iter_extension_candidates(extension_dir, entry_filenames):
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue

    return None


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

            subclass = _find_extension_subclass(module, full_module_name=full_module_name, expected_type=expected_type)

            if subclass is not None:
                loaded_ok = True
                return subclass
        finally:
            if not loaded_ok:
                _rollback_module_entries(active_module_registry, full_module_name, previous_module)

                if added_sys_path is not None and added_sys_path in active_search_path:
                    active_search_path.remove(added_sys_path)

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
    except Exception as error:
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
    expected_type: type[object],
) -> type[object] | None:
    """Return the first concrete subclass of ``expected_type`` defined within ``module``."""

    for _, obj in inspect.getmembers(module, inspect.isclass):
        is_extension_module = obj.__module__ == full_module_name or obj.__module__.startswith(f"{full_module_name}.")

        if is_extension_module and issubclass(obj, expected_type) and obj is not expected_type:
            return obj

    return None


def _rollback_module_entries(
    registry: MutableMapping[str, ModuleType],
    full_module_name: str,
    previous_module: ModuleType | None,
) -> None:
    """Restore the target module entry and remove any submodules loaded under its prefix."""

    prefix = f"{full_module_name}."

    for key in [name for name in registry if name.startswith(prefix)]:
        registry.pop(key, None)

    if previous_module is None:
        registry.pop(full_module_name, None)
    else:
        registry[full_module_name] = previous_module
