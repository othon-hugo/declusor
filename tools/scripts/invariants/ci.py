"""CI workflow invariants enforcing ``make``-only execution steps."""

import re
from pathlib import Path

from .config import REPO_ROOT

_RUN_LINE_RE = re.compile(r"^\s*(?:-\s*)?run:\s*(.*)$")


def check_ci_make_only(ci_workflow_path: Path) -> list[str]:
    """Verify every ``run:`` step in ``.github/workflows/ci.yml`` invokes a ``make`` target."""

    if not ci_workflow_path.is_file():
        return []

    violations: list[str] = []
    rel_path = ci_workflow_path.relative_to(REPO_ROOT)

    for lineno, line in enumerate(ci_workflow_path.read_text(encoding="utf-8").splitlines(), start=1):
        match = _RUN_LINE_RE.match(line)
        if match is None:
            continue

        command = match.group(1).strip()
        if not command.startswith("make "):
            violations.append(f"[ci] Step at {rel_path}:{lineno} must invoke a 'make <target>' command, got: {command!r}")

    return violations
