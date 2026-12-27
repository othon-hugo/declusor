"""Core test suite and kernel structural and extension-isolation checks."""

import ast
from pathlib import Path

from ._ast import parse_file_ast
from .config import FORBIDDEN_EXTENSION_IMPORTS, REPO_ROOT


def check_core_extension_isolation(roots: tuple[Path, ...]) -> list[str]:
    """Ensure kernel ``src/declusor/`` and core ``tests/`` contain zero imports of concrete extensions."""

    violations: list[str] = []

    for root in roots:
        if not root.is_dir():
            continue

        for py_file in sorted(root.rglob("*.py")):
            violations.extend(_check_file_extension_isolation(py_file))

    return violations


def _check_file_extension_isolation(py_file: Path) -> list[str]:
    """Return violations for any forbidden extension imports inside ``py_file``."""

    tree = parse_file_ast(py_file)
    rel_path = py_file.relative_to(REPO_ROOT)
    violations: list[str] = []

    for node in ast.walk(tree):
        for imported_name, lineno in _iter_imported_names(node):
            top_pkg = imported_name.split(".", maxsplit=1)[0]

            if top_pkg in FORBIDDEN_EXTENSION_IMPORTS:
                violations.append(f"[isolation] Forbidden extension import {imported_name!r} in {rel_path}:{lineno}")

    return violations


def _iter_imported_names(node: ast.AST) -> list[tuple[str, int]]:
    """Return ``(module_name, lineno)`` pairs referenced by an import AST node."""

    if isinstance(node, ast.Import):
        return [(alias.name, node.lineno) for alias in node.names]

    if isinstance(node, ast.ImportFrom) and node.module is not None:
        return [(node.module, node.lineno)]

    return []


def check_class_based_tests(tests_root: Path) -> list[str]:
    """Ensure every test function under ``tests/`` is grouped inside a ``Test*`` class."""

    violations: list[str] = []

    for test_file in sorted(tests_root.rglob("test_*.py")):
        tree = parse_file_ast(test_file)

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                violations.append(
                    f"[test-style] Loose top-level test function {node.name!r} in {test_file.relative_to(REPO_ROOT)}:{node.lineno}; "
                    "group tests inside a class."
                )

    return violations
