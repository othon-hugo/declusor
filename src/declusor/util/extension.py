"""Extension discovery, layout detection, and dynamic module loading utilities."""

import importlib.util
import inspect
import sys
import threading
import warnings
from collections.abc import MutableMapping, MutableSequence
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

    candidates: list[Path] = [extension_dir / "src" / extension_dir.name / filename for filename in entry_filenames]

    src_dir = extension_dir / "src"

    if src_dir.is_dir():
        for child in sorted(src_dir.iterdir()):
            if child.is_dir() and not child.name.startswith((".", "_")):
                for filename in entry_filenames:
                    candidates.append(child / filename)

    for filename in entry_filenames:
        candidates.append(extension_dir / filename)

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    return None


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
            try:
                spec = importlib.util.spec_from_file_location(
                    full_module_name,
                    file_path,
                    submodule_search_locations=search_locations,
                )

                if not spec or not spec.loader:
                    return None

                module = importlib.util.module_from_spec(spec)
                active_module_registry[full_module_name] = module
                spec.loader.exec_module(module)
            except Exception as error:
                warnings.warn(
                    f"Failed to import extension candidate {file_path}: {type(error).__name__}: {error}",
                    config.DeclusorWarning,
                    stacklevel=2,
                )
                return None

            for _, obj in inspect.getmembers(module, inspect.isclass):
                is_extension_module = obj.__module__ == full_module_name or obj.__module__.startswith(f"{full_module_name}.")

                if is_extension_module and issubclass(obj, expected_type) and obj is not expected_type:
                    loaded_ok = True
                    return obj
        finally:
            if not loaded_ok:
                _rollback_module_entries(active_module_registry, full_module_name, previous_module)

                if added_sys_path is not None and added_sys_path in active_search_path:
                    active_search_path.remove(added_sys_path)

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
