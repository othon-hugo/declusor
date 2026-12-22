"""Package README.md structure and module table coverage checks."""

import re
from pathlib import Path

from .config import README_EXEMPT_PACKAGES

_REQUIRED_HEADING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("# ", re.compile(r"^# ", re.MULTILINE)),
    ("## Modules", re.compile(r"^## Modules$", re.MULTILINE)),
    ("## Design Principles", re.compile(r"^## Design Principles$", re.MULTILINE)),
)


def check_package_readmes(src_root: Path) -> list[str]:
    """Verify every package README exists, has required sections, and lists every public module."""

    violations: list[str] = []

    for pkg_init in sorted(src_root.rglob("__init__.py")):
        rel_pkg = pkg_init.parent.relative_to(src_root)
        if rel_pkg in README_EXEMPT_PACKAGES:
            continue

        readme = pkg_init.parent / "README.md"
        if not readme.is_file():
            violations.append(f"[docs] Missing package README.md in src/declusor/{rel_pkg.as_posix()}")
            continue

        content = readme.read_text(encoding="utf-8")
        for heading, pattern in _REQUIRED_HEADING_PATTERNS:
            if pattern.search(content) is None:
                violations.append(f"[docs] Missing required heading {heading!r} in src/declusor/{(rel_pkg / 'README.md').as_posix()}")

        for module_file in sorted(pkg_init.parent.glob("*.py")):
            if module_file.name.startswith("_"):
                continue

            if f"`{module_file.stem}`" not in content and f"`{module_file.name}`" not in content:
                violations.append(f"[docs] Module '{module_file.stem}' is not documented in src/declusor/{(rel_pkg / 'README.md').as_posix()}")

    return violations
