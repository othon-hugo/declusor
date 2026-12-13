"""CLI entry point for ``python -m mdlint``."""

import sys

from mdlint import REPO_ROOT, lint_markdown_files


def main() -> int:
    """Lint all repository Markdown files and return a POSIX exit code."""

    violations = lint_markdown_files(REPO_ROOT)

    if violations:
        for violation in violations:
            print(violation, file=sys.stderr)
        print(f"\nFound {len(violations)} Markdown lint violation(s).", file=sys.stderr)
        return 1

    print("All Markdown checks passed!")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
