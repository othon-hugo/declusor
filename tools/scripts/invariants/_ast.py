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
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if len(parts) >= 2 and parts[0] == "declusor":
                    found.append((parts[1], node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            parts = node.module.split(".")
            if parts[0] == "declusor":
                if len(parts) >= 2:
                    found.append((parts[1], node.lineno))
                else:
                    for alias in node.names:
                        found.append((alias.name, node.lineno))

    return found
