"""Filesystem generation logic for Declusor plugin scaffolding."""

import re
from pathlib import Path
from typing import Final

from .templates import render_implant_files, render_transport_files

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
_NAME_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[a-z][a-z0-9_]*$")


def validate_plugin_name(name: str) -> str:
    """Validate that ``name`` is a non-empty ``snake_case`` Python identifier.

    Raises:
        ValueError: If ``name`` does not match ``^[a-z][a-z0-9_]*$``.
    """

    normalized = name.strip()

    if not _NAME_PATTERN.match(normalized):
        raise ValueError(f"Invalid plugin name {name!r}: expected lowercase snake_case matching '^[a-z][a-z0-9_]*$'.")

    return normalized


def _write_tree(target_dir: Path, files: dict[str, str], *, force: bool) -> list[Path]:
    """Materialize ``files`` under ``target_dir``."""

    if target_dir.exists() and not force:
        raise FileExistsError(f"Target directory already exists: {target_dir}. Pass --force to overwrite.")

    written: list[Path] = []

    for rel_path, content in files.items():
        destination = target_dir / rel_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        written.append(destination)

    return written


def scaffold_implant(name: str, *, out_dir: Path | None = None, force: bool = False) -> Path:
    """Create a new implant plugin package skeleton and return its directory."""

    validated = validate_plugin_name(name)
    base_dir = out_dir if out_dir is not None else REPO_ROOT / "plugins" / "implants"
    target_dir = base_dir / validated

    _write_tree(target_dir, render_implant_files(validated), force=force)
    return target_dir


def scaffold_transport(name: str, *, out_dir: Path | None = None, force: bool = False) -> Path:
    """Create a new transport plugin package skeleton and return its directory."""

    validated = validate_plugin_name(name)
    base_dir = out_dir if out_dir is not None else REPO_ROOT / "plugins" / "transports"
    target_dir = base_dir / validated

    _write_tree(target_dir, render_transport_files(validated), force=force)
    return target_dir
