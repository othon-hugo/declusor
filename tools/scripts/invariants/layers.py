"""Unidirectional architectural layer import and self-namespace boundary checks."""

import ast
from pathlib import Path

from ._ast import extract_declusor_subpackage_imports, parse_file_ast
from .config import LAYER_ALLOWED_IMPORTS, REPO_ROOT


def check_layer_import_boundaries(src_root: Path) -> list[str]:
    """Enforce unidirectional downward import rules across all architectural layers."""

    violations: list[str] = []

    for child in sorted(src_root.iterdir()):
        if child.is_dir() and (child / "__init__.py").is_file() and child.name not in LAYER_ALLOWED_IMPORTS:
            violations.append(f"[architecture] Unregistered layer package 'src/declusor/{child.name}' is missing from LAYER_ALLOWED_IMPORTS")

    for layer_name, allowed in LAYER_ALLOWED_IMPORTS.items():
        layer_dir = src_root / layer_name
        if not layer_dir.is_dir():
            continue

        for py_file in sorted(layer_dir.rglob("*.py")):
            violations.extend(_check_file_layer_imports(py_file, layer_name=layer_name, allowed=allowed))

    return violations


def _check_file_layer_imports(py_file: Path, *, layer_name: str, allowed: frozenset[str]) -> list[str]:
    """Return violations for disallowed ``declusor.*`` imports inside a single file."""

    tree = parse_file_ast(py_file)
    rel_path = py_file.relative_to(REPO_ROOT)

    return [
        f"[architecture] Layer '{layer_name}' cannot import 'declusor.{imported_pkg}' ({rel_path}:{lineno})"
        for imported_pkg, lineno in extract_declusor_subpackage_imports(tree)
        if imported_pkg not in allowed
    ]


def check_no_self_namespace_imports(src_root: Path) -> list[str]:
    """Ensure modules never import their own package namespace via ``from declusor import <pkg>``."""

    violations: list[str] = []

    for py_file in sorted(src_root.rglob("*.py")):
        rel = py_file.relative_to(src_root)
        if len(rel.parts) < 2:
            continue

        own_layer = rel.parts[0]
        tree = parse_file_ast(py_file)
        rel_path = py_file.relative_to(REPO_ROOT)

        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.level != 0 or node.module != "declusor":
                continue

            for alias in node.names:
                if alias.name == own_layer:
                    violations.append(
                        f"[architecture] Module {rel_path}:{node.lineno} must not import its own package namespace 'declusor.{own_layer}'"
                    )

    return violations
