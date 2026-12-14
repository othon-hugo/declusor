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
            tree = parse_file_ast(py_file)

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top_pkg = alias.name.split(".", maxsplit=1)[0]

                        if top_pkg in FORBIDDEN_EXTENSION_IMPORTS:
                            violations.append(
                                f"[isolation] Forbidden extension import {alias.name!r} in {py_file.relative_to(REPO_ROOT)}:{node.lineno}"
                            )
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    top_pkg = node.module.split(".", maxsplit=1)[0]

                    if top_pkg in FORBIDDEN_EXTENSION_IMPORTS:
                        violations.append(f"[isolation] Forbidden extension import {node.module!r} in {py_file.relative_to(REPO_ROOT)}:{node.lineno}")

    return violations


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
