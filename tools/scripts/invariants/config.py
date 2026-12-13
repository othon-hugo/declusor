"""Paths and static rule configuration for repository invariant checks."""

from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
PYPROJECT_PATH: Final[Path] = REPO_ROOT / "pyproject.toml"
WORKFLOWS_DIR: Final[Path] = REPO_ROOT / ".github" / "workflows"
CI_WORKFLOW_PATH: Final[Path] = WORKFLOWS_DIR / "ci.yml"
SRC_ROOT: Final[Path] = REPO_ROOT / "src" / "declusor"
TESTS_ROOT: Final[Path] = REPO_ROOT / "tests"
UNIT_ROOT: Final[Path] = TESTS_ROOT / "unit"

FORBIDDEN_TEST_PLUGIN_IMPORTS: Final[frozenset[str]] = frozenset({"declusor_py_socket", "declusor_shell_socket"})

RUNTIME_DEP_EXEMPT_LAYERS: Final[frozenset[str]] = frozenset({"testing"})

LAYER_ALLOWED_IMPORTS: Final[dict[str, frozenset[str]]] = {
    "config": frozenset({"config"}),
    "util": frozenset({"config", "util"}),
    "contract": frozenset({"config", "contract"}),
    "transport": frozenset({"config", "util", "contract", "transport"}),
    "command": frozenset({"config", "util", "contract", "command"}),
    "presentation": frozenset({"config", "util", "contract", "presentation"}),
    "controller": frozenset({"config", "util", "contract", "command", "controller"}),
    "core": frozenset({"config", "util", "contract", "controller", "transport", "core"}),
    "app": frozenset({"config", "util", "contract", "controller", "transport", "presentation", "core", "app"}),
    "testing": frozenset({"config", "util", "contract", "command", "controller", "transport", "presentation", "core", "testing"}),
}

README_EXEMPT_PACKAGES: Final[frozenset[Path]] = frozenset({Path("."), Path("testing/doubles")})
