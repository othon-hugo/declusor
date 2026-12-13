"""Zero-dependency Markdown quality linter for repository documentation."""

from mdlint.config import REPO_ROOT
from mdlint.rules import check_markdown_file, lint_markdown_files

__all__ = [
    "REPO_ROOT",
    "check_markdown_file",
    "lint_markdown_files",
]
