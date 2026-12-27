"""Shared AST parsing and import extraction helpers for invariant checks."""

import ast
from pathlib import Path


def parse_file_ast(py_file: Path) -> ast.Module:
    """Parse a UTF-8 Python source file into an AST module."""

    return ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))


def extract_declusor_subpackage_imports(tree: ast.AST) -> list[tuple[str, int]]:
    """Return ``(subpackage_name, lineno)`` for all ``declusor.*`` imports in an AST."""

    found: list[tuple[str, int]] = []

    for node in ast.walk(tree):
        found.extend(_extract_from_node(node))

    return found


def _extract_from_node(node: ast.AST) -> list[tuple[str, int]]:
    """Extract ``(subpackage_name, lineno)`` entries from a single import AST node."""

    if isinstance(node, ast.Import):
        return [(parts[1], node.lineno) for alias in node.names if len(parts := alias.name.split(".")) >= 2 and parts[0] == "declusor"]

    if not isinstance(node, ast.ImportFrom) or node.module is None:
        return []

    parts = node.module.split(".")

    if parts[0] != "declusor":
        return []

    if len(parts) >= 2:
        return [(parts[1], node.lineno)]

    return [(alias.name, node.lineno) for alias in node.names]
