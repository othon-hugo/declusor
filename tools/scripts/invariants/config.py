"""Paths and static rule configuration for repository invariant checks."""

from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
PYPROJECT_PATH: Final[Path] = REPO_ROOT / "pyproject.toml"
WORKFLOWS_DIR: Final[Path] = REPO_ROOT / ".github" / "workflows"
SRC_ROOT: Final[Path] = REPO_ROOT / "src" / "declusor"
TESTS_ROOT: Final[Path] = REPO_ROOT / "tests"
UNIT_ROOT: Final[Path] = TESTS_ROOT / "unit"
IMPLANTS_ROOT: Final[Path] = REPO_ROOT / "plugins" / "implants"
TRANSPORTS_ROOT: Final[Path] = REPO_ROOT / "plugins" / "transports"


def discover_extension_packages() -> frozenset[str]:
    """Discover all top-level Python package names under ``plugins/implants/*/src/*`` and ``plugins/transports/*/src/*``."""

    packages: set[str] = {
        "declusor_py_socket",
        "declusor_shell_socket",
        "declusor_transport_tcp",
        "declusor_transport_xor",
        "declusor_transport_hmac",
    }

    for root in (IMPLANTS_ROOT, TRANSPORTS_ROOT):
        if not root.is_dir():
            continue

        for ext_dir in root.iterdir():
            src_dir = ext_dir / "src"

            if not src_dir.is_dir():
                continue

            for pkg in src_dir.iterdir():
                if pkg.is_dir() and not pkg.name.startswith((".", "_")):
                    packages.add(pkg.name)

    return frozenset(packages)


FORBIDDEN_EXTENSION_IMPORTS: Final[frozenset[str]] = discover_extension_packages()

RUNTIME_DEP_EXEMPT_LAYERS: Final[frozenset[str]] = frozenset({"testing"})

LAYER_ALLOWED_IMPORTS: Final[dict[str, frozenset[str]]] = {
    "config": frozenset({"config"}),
    "util": frozenset({"config", "util"}),
    "contract": frozenset({"config", "contract"}),
    "transport": frozenset({"config", "util", "contract", "transport"}),
    "command": frozenset({"config", "util", "contract", "command"}),
    "presentation": frozenset({"config", "util", "contract", "presentation"}),
    "controller": frozenset({"config", "util", "contract", "command", "controller"}),
    "sdk": frozenset({"config", "util", "contract", "controller", "sdk"}),
    "core": frozenset({"config", "util", "contract", "controller", "sdk", "core"}),
    "app": frozenset({"config", "util", "contract", "controller", "presentation", "sdk", "core", "app"}),
    "main": frozenset({"config", "util", "contract", "presentation", "sdk", "core", "app", "main"}),
    "testing": frozenset({"config", "util", "contract", "command", "controller", "presentation", "sdk", "core", "testing"}),
}

README_EXEMPT_PACKAGES: Final[frozenset[Path]] = frozenset({Path("."), Path("testing/doubles")})
