"""Zero external runtime dependency checks for the core ``declusor`` package."""

import ast
import re
import sys
import tomllib
from pathlib import Path

from ._ast import parse_file_ast
from .config import REPO_ROOT, RUNTIME_DEP_EXEMPT_LAYERS

_PEP503_NORMALIZE_RE = re.compile(r"[-_.]+")
_REQ_NAME_RE = re.compile(
    r"^\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)"
    r"\s*(?:\[[A-Za-z0-9._,\s-]+\])?"
    r"\s*(?:(?:===|~=|[<>]=?|[!=]=)\s*[A-Za-z0-9.*+!_-]+"
    r"(?:\s*,\s*(?:===|~=|[<>]=?|[!=]=)\s*[A-Za-z0-9.*+!_-]+)*)?"
    r"\s*(?:;.*)?$"
)


def _normalize_dist_name(name: str) -> str:
    """Normalize a Python distribution name according to PEP 503."""

    return _PEP503_NORMALIZE_RE.sub("-", name).lower()


def _discover_first_party_distributions(repo_root: Path) -> frozenset[str]:
    """Discover normalized distribution names of first-party workspace plugins."""

    discovered: set[str] = set()

    for category in ("implants", "transports"):
        category_root = repo_root / "plugins" / category
        if not category_root.is_dir():
            continue

        for pyproject in sorted(category_root.glob("*/pyproject.toml")):
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            project_section = data.get("project", {})
            if isinstance(project_section, dict):
                raw_name = project_section.get("name")
                if isinstance(raw_name, str) and raw_name.strip():
                    discovered.add(_normalize_dist_name(raw_name.strip()))

    return frozenset(discovered)


def check_zero_runtime_dependencies(pyproject_path: Path, src_root: Path) -> list[str]:
    """Verify the core package declares only first-party plugins and imports zero third-party deps."""

    violations: list[str] = []
    allowed_distributions = _discover_first_party_distributions(pyproject_path.parent)

    pyproject_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    project_section = pyproject_data.get("project", {})
    if isinstance(project_section, dict):
        declared_deps = project_section.get("dependencies", [])
        if not isinstance(declared_deps, list):
            violations.append(f"[dependencies] Core pyproject.toml [project].dependencies must be a list, got: {type(declared_deps).__name__}")
        else:
            seen_distributions: set[str] = set()
            for requirement in declared_deps:
                if not isinstance(requirement, str):
                    violations.append(f"[dependencies] Core pyproject.toml contains non-string dependency: {requirement!r}")
                    continue

                match = _REQ_NAME_RE.match(requirement)
                if match is None:
                    violations.append(f"[dependencies] Core pyproject.toml contains malformed dependency requirement: {requirement!r}")
                    continue

                dist_name = _normalize_dist_name(match.group(1))
                if dist_name in seen_distributions:
                    violations.append(f"[dependencies] Core pyproject.toml declares duplicate dependency: {requirement!r}")
                    continue
                seen_distributions.add(dist_name)

                if dist_name not in allowed_distributions:
                    violations.append(f"[dependencies] Core pyproject.toml must not declare third-party dependency: {requirement!r}")

    for py_file in sorted(src_root.rglob("*.py")):
        rel = py_file.relative_to(src_root)
        if rel.parts and rel.parts[0] in RUNTIME_DEP_EXEMPT_LAYERS:
            continue

        tree = parse_file_ast(py_file)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue

            if isinstance(node, ast.Import):
                imported_roots = [alias.name.split(".", maxsplit=1)[0] for alias in node.names]
            elif node.level == 0 and node.module is not None:
                imported_roots = [node.module.split(".", maxsplit=1)[0]]
            else:
                continue

            for root_mod in imported_roots:
                if root_mod != "declusor" and root_mod not in sys.stdlib_module_names:
                    violations.append(f"[dependencies] Non-stdlib runtime import {root_mod!r} in {py_file.relative_to(REPO_ROOT)}:{node.lineno}")

    return violations
