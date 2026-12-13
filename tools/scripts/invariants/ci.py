"""CI workflow invariants enforcing ``make``-only execution steps."""

import re
from pathlib import Path

from .config import REPO_ROOT

_RUN_LINE_RE = re.compile(r"^\s*(?:-\s*)?run:\s*(.*)$")


def check_ci_make_only(ci_workflow_path: Path) -> list[str]:
    """Verify every ``run:`` step in GitHub workflow file(s) invokes a ``make`` target."""

    if ci_workflow_path.is_dir():
        workflow_files = sorted(p for p in ci_workflow_path.iterdir() if p.is_file() and p.suffix in {".yml", ".yaml"})
    elif ci_workflow_path.is_file():
        workflow_files = [ci_workflow_path]
    else:
        return []

    violations: list[str] = []

    for workflow_file in workflow_files:
        rel_path = workflow_file.relative_to(REPO_ROOT)

        for lineno, line in enumerate(workflow_file.read_text(encoding="utf-8").splitlines(), start=1):
            match = _RUN_LINE_RE.match(line)
            if match is None:
                continue

            command = match.group(1).strip()
            if not command.startswith("make "):
                violations.append(f"[ci] Step at {rel_path}:{lineno} must invoke a 'make <target>' command, got: {command!r}")

    return violations
