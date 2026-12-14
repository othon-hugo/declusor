"""Static architectural and repository invariant checks for Declusor."""

from invariants.ci import check_ci_make_only
from invariants.dependencies import check_zero_runtime_dependencies
from invariants.docs import check_package_readmes
from invariants.layers import check_layer_import_boundaries, check_no_self_namespace_imports
from invariants.parity import check_unit_test_parity
from invariants.tests import check_class_based_tests, check_core_extension_isolation

from .config import PYPROJECT_PATH, SRC_ROOT, TESTS_ROOT, UNIT_ROOT, WORKFLOWS_DIR


def run_all_checks() -> list[str]:
    """Run every repository invariant check and return all collected violations."""

    return [
        *check_unit_test_parity(SRC_ROOT, UNIT_ROOT),
        *check_core_extension_isolation((SRC_ROOT, TESTS_ROOT)),
        *check_layer_import_boundaries(SRC_ROOT),
        *check_no_self_namespace_imports(SRC_ROOT),
        *check_zero_runtime_dependencies(PYPROJECT_PATH, SRC_ROOT),
        *check_class_based_tests(TESTS_ROOT),
        *check_package_readmes(SRC_ROOT),
        *check_ci_make_only(WORKFLOWS_DIR),
    ]


__all__ = [
    "check_ci_make_only",
    "check_class_based_tests",
    "check_core_extension_isolation",
    "check_layer_import_boundaries",
    "check_no_self_namespace_imports",
    "check_package_readmes",
    "check_unit_test_parity",
    "check_zero_runtime_dependencies",
    "run_all_checks",
]
