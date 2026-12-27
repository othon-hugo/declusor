"""Markdown validation rules (links, fenced code blocks, headings, EOF newline)."""

import re
from pathlib import Path

from .config import REPO_ROOT, SKIP_DIRS

_FENCE_RE = re.compile(r"^(`{3,}|~{3,})(.*)$")
_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "#", "file://")


def check_markdown_file(md_file: Path, *, repo_root: Path = REPO_ROOT) -> list[str]:
    """Validate a single Markdown file against repository documentation rules."""

    violations: list[str] = []
    rel = md_file.relative_to(repo_root)
    raw_text = md_file.read_text(encoding="utf-8")

    if raw_text and not raw_text.endswith("\n"):
        violations.append(f"[mdlint] Missing trailing newline at EOF in {rel}")

    lines = raw_text.splitlines()
    in_fence = False
    fence_char = ""
    fence_len = 0
    has_h1 = False

    for lineno, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        fence_match = _FENCE_RE.match(stripped)

        if fence_match is not None:
            marker, info = fence_match.group(1), fence_match.group(2).strip()

            if not in_fence:
                in_fence = True
                fence_char, fence_len = marker[0], len(marker)
                if not info:
                    violations.append(f"[mdlint] Fenced code block without language tag at {rel}:{lineno}")
            elif marker[0] == fence_char and len(marker) >= fence_len and not info:
                in_fence = False

            continue

        if in_fence:
            continue

        if stripped.startswith("# ") or "<h1>" in stripped.lower():
            has_h1 = True

        violations.extend(_check_line_links(line, md_file=md_file, rel=rel, lineno=lineno))

    if in_fence:
        violations.append(f"[mdlint] Unclosed fenced code block in {rel}")

    if lines and not has_h1:
        violations.append(f"[mdlint] Missing top-level H1 heading in {rel}")

    return violations


def _check_line_links(line: str, *, md_file: Path, rel: Path, lineno: int) -> list[str]:
    """Validate all relative Markdown links occurring on a single line."""

    violations: list[str] = []

    for link_match in _LINK_RE.finditer(line):
        target = link_match.group(1).strip().split()[0]

        if target.startswith(_EXTERNAL_SCHEMES):
            continue

        path_part = target.split("#", maxsplit=1)[0]

        if not path_part:
            continue

        if not (md_file.parent / path_part).resolve().exists():
            violations.append(f"[mdlint] Broken relative link {target!r} at {rel}:{lineno}")

    return violations


def lint_markdown_files(root: Path = REPO_ROOT) -> list[str]:
    """Lint all tracked Markdown files under ``root``."""

    violations: list[str] = []

    for md_file in sorted(root.rglob("*.md")):
        if any(part in SKIP_DIRS for part in md_file.relative_to(root).parts):
            continue

        violations.extend(check_markdown_file(md_file, repo_root=root))

    return violations
