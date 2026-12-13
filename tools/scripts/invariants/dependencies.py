"""Zero external runtime dependency checks for the core ``declusor`` package."""

import ast
import sys
import tomllib
from pathlib import Path

from ._ast import parse_file_ast
from .config import REPO_ROOT, RUNTIME_DEP_EXEMPT_LAYERS


def check_zero_runtime_dependencies(pyproject_path: Path, src_root: Path) -> list[str]:
    """Verify the core package declares and imports zero third-party runtime dependencies."""

    violations: list[str] = []

    pyproject_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    project_section = pyproject_data.get("project", {})
    if isinstance(project_section, dict):
        declared_deps = project_section.get("dependencies", [])
        if declared_deps:
            violations.append(f"[dependencies] Core pyproject.toml must declare zero runtime dependencies, found: {declared_deps!r}")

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
