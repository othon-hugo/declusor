"""Python compilation, AST source sanitization, and bytecode serialization utilities."""

import ast
import importlib.util
import marshal
import platform
import sys
import types
from typing import Final

__all__ = [
    "NativeSourceSanitizer",
    "check_bytecode_compatibility",
    "compile_and_serialize",
    "compile_source",
    "sanitize_source",
    "serialize_code",
]

_DEFAULT_FILENAME: Final[str] = "<remote>"
_DEFAULT_OPTIMIZE_LEVEL: Final[int] = 2
_DEFAULT_IMPLEMENTATION: Final[str] = "CPython"
_MIN_VERSION_COMPONENTS: Final[int] = 2


def compile_and_serialize(
    source: str,
    filename: str = _DEFAULT_FILENAME,
    optimize: int = _DEFAULT_OPTIMIZE_LEVEL,
    *,
    sanitize: bool = False,
) -> bytes:
    """Compile Python source and serialize the resulting code object to bytes.

    Args:
        source: Python source code string.
        filename: Diagnostic filename metadata.
        optimize: Compiler optimization level (default 2).
        sanitize: Whether to run AST-level source sanitization before compiling.

    Returns:
        Marshaled bytecode payload ready for network transport.
    """

    code_source = sanitize_source(source) if sanitize else source
    code = compile_source(code_source, filename, optimize=optimize)

    return serialize_code(code)


def sanitize_source(
    source: str,
    *,
    strip_docstrings: bool = True,
    strip_annotations: bool = True,
    strip_asserts: bool = True,
) -> str:
    """Sanitize Python source by removing comments, docstrings, annotations, and asserts.

    Args:
        source: Raw Python source code string.
        strip_docstrings: Whether to strip module, class, and function docstrings.
        strip_annotations: Whether to remove parameter, return, and variable type hints.
        strip_asserts: Whether to eliminate assertion statements.

    Returns:
        Cleaned, syntactically valid Python source code string.
    """

    tree = ast.parse(source)

    sanitizer = NativeSourceSanitizer(
        strip_docstrings=strip_docstrings,
        strip_annotations=strip_annotations,
        strip_asserts=strip_asserts,
    )

    cleaned_tree = sanitizer.visit(tree)
    ast.fix_missing_locations(cleaned_tree)

    return ast.unparse(cleaned_tree)


def compile_source(
    source: str,
    filename: str = _DEFAULT_FILENAME,
    optimize: int = _DEFAULT_OPTIMIZE_LEVEL,
) -> types.CodeType:
    """Compile Python source code into an executable code object.

    Args:
        source: Python source code string.
        filename: Diagnostic filename metadata included in stack traces.
        optimize: Compiler optimization level (default 2 removes asserts and docstrings).

    Returns:
        Compiled executable CodeType object.

    Raises:
        SyntaxError: If source contains invalid Python syntax.
    """

    return compile(source, filename, "exec", optimize=optimize)


def serialize_code(code: types.CodeType) -> bytes:
    """Serialize a Python code object into bytes using CPython marshal.

    Args:
        code: Compiled code object.

    Returns:
        Marshaled bytecode payload.
    """

    return marshal.dumps(code)


def check_bytecode_compatibility(
    client_magic: bytes | str,
    client_version: tuple[int, ...] | list[int],
    client_implementation: str = _DEFAULT_IMPLEMENTATION,
) -> bool:
    """Evaluate whether client and host share compatible Python bytecode formats.

    Bytecode compatibility requires matching Python implementations (e.g. CPython),
    identical CPython bytecode magic numbers (``importlib.util.MAGIC_NUMBER``), and
    matching major and minor Python version numbers.

    Args:
        client_magic: Client bytecode magic number as bytes or hex string.
        client_version: Client Python version tuple or list (e.g. ``[3, 12, 1]``).
        client_implementation: Python implementation string (default ``'CPython'``).

    Returns:
        True if bytecode compiled on the host can safely execute on client.
    """

    if not isinstance(client_implementation, str) or client_implementation != platform.python_implementation():
        return False

    if isinstance(client_magic, str):
        try:
            magic_bytes = bytes.fromhex(client_magic)
        except ValueError:
            return False
    elif isinstance(client_magic, bytes):
        magic_bytes = client_magic
    else:
        return False

    if magic_bytes != importlib.util.MAGIC_NUMBER:
        return False

    if not isinstance(client_version, (list, tuple)) or len(client_version) < _MIN_VERSION_COMPONENTS:
        return False

    major_minor = client_version[:_MIN_VERSION_COMPONENTS]

    if any(isinstance(part, bool) or not isinstance(part, int) for part in major_minor):
        return False

    return tuple(major_minor) == sys.version_info[:_MIN_VERSION_COMPONENTS]


class NativeSourceSanitizer(ast.NodeTransformer):
    """Prunes comments, docstrings, type annotations, and asserts from Python AST."""

    def __init__(
        self,
        *,
        strip_docstrings: bool = True,
        strip_annotations: bool = True,
        strip_asserts: bool = True,
    ) -> None:
        """Initialize AST sanitizer with configurable stripping toggles."""

        super().__init__()

        self.strip_docstrings = strip_docstrings
        self.strip_annotations = strip_annotations
        self.strip_asserts = strip_asserts

    def visit_Module(self, node: ast.Module) -> ast.Module:
        """Visit module node and strip top-level docstring."""

        self.generic_visit(node)
        self._strip_docstring(node.body)

        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        """Visit function definition and strip docstring and type annotations."""

        self.generic_visit(node)
        self._strip_docstring(node.body)
        self._ensure_non_empty_body(node.body)
        self._strip_function_annotations(node)

        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        """Visit async function definition and strip docstring and type annotations."""

        self.generic_visit(node)
        self._strip_docstring(node.body)
        self._ensure_non_empty_body(node.body)
        self._strip_function_annotations(node)

        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        """Visit class definition and strip docstring."""

        self.generic_visit(node)
        self._strip_docstring(node.body)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_If(self, node: ast.If) -> ast.If:
        """Visit if statement and ensure its primary body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_For(self, node: ast.For) -> ast.For:
        """Visit for loop and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.AsyncFor:
        """Visit async for loop and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_While(self, node: ast.While) -> ast.While:
        """Visit while loop and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_With(self, node: ast.With) -> ast.With:
        """Visit with block and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_AsyncWith(self, node: ast.AsyncWith) -> ast.AsyncWith:
        """Visit async with block and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        """Visit except handler and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_match_case(self, node: ast.match_case) -> ast.match_case:
        """Visit match case branch and ensure its body remains non-empty."""

        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        return node

    def visit_Try(self, node: ast.Try) -> ast.Try:
        """Visit try statement and preserve non-empty try and finally bodies."""

        had_finalbody = bool(node.finalbody)
        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        if had_finalbody:
            self._ensure_non_empty_body(node.finalbody)

        return node

    def visit_TryStar(self, node: ast.TryStar) -> ast.TryStar:
        """Visit try* statement and preserve non-empty try and finally bodies."""

        had_finalbody = bool(node.finalbody)
        self.generic_visit(node)
        self._ensure_non_empty_body(node.body)

        if had_finalbody:
            self._ensure_non_empty_body(node.finalbody)

        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST | None:
        """Convert typed variable declaration ``x: int = 1`` into simple ``x = 1``."""

        if not self.strip_annotations:
            return node

        if node.value is None:
            return None

        return ast.Assign(targets=[node.target], value=node.value)

    def visit_Assert(self, node: ast.Assert) -> ast.AST | None:
        """Strip development assertion statements if enabled."""

        if self.strip_asserts:
            return None

        return node

    def _strip_docstring(self, body: list[ast.stmt]) -> None:
        """Remove docstring node if present as the first statement in a body."""

        if not self.strip_docstrings:
            return

        match body:
            case [ast.Expr(value=ast.Constant(value=str())), *rest]:
                body[:] = rest

    def _strip_function_annotations(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Clear return and parameter annotations on a function AST node."""

        if not self.strip_annotations:
            return

        node.returns = None

        for arg in node.args.args + node.args.posonlyargs + node.args.kwonlyargs:
            arg.annotation = None

        if node.args.vararg:
            node.args.vararg.annotation = None

        if node.args.kwarg:
            node.args.kwarg.annotation = None

    @staticmethod
    def _ensure_non_empty_body(body: list[ast.stmt]) -> None:
        """Insert ``pass`` if stripping emptied a compound block body."""

        if not body:
            body.append(ast.Pass())
