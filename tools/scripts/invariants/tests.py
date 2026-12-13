"""Core test suite structural and plugin-isolation checks."""

import ast
from pathlib import Path

from ._ast import parse_file_ast
from .config import FORBIDDEN_TEST_PLUGIN_IMPORTS, REPO_ROOT


def check_core_test_plugin_isolation(tests_root: Path) -> list[str]:
    """Ensure core ``tests/`` contains zero imports of concrete plugin packages."""

    violations: list[str] = []

    for py_file in sorted(tests_root.rglob("*.py")):
        tree = parse_file_ast(py_file)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_pkg = alias.name.split(".", maxsplit=1)[0]
                    if top_pkg in FORBIDDEN_TEST_PLUGIN_IMPORTS:
                        violations.append(f"[isolation] Forbidden plugin import {alias.name!r} in {py_file.relative_to(REPO_ROOT)}:{node.lineno}")
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                top_pkg = node.module.split(".", maxsplit=1)[0]
                if top_pkg in FORBIDDEN_TEST_PLUGIN_IMPORTS:
                    violations.append(f"[isolation] Forbidden plugin import {node.module!r} in {py_file.relative_to(REPO_ROOT)}:{node.lineno}")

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
