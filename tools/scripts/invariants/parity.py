"""1:1 prefix-based unit-test parity verification between ``src/declusor/`` and ``tests/unit/``."""

from pathlib import Path


def check_unit_test_parity(src_root: Path, unit_root: Path) -> list[str]:
    """Verify prefix-based 1:1 parity between ``src_root`` and ``unit_root``."""

    violations: list[str] = []

    for pkg_init in sorted(src_root.rglob("__init__.py")):
        rel_pkg = pkg_init.parent.relative_to(src_root)
        if rel_pkg == Path("."):
            continue

        unit_pkg_dir = unit_root / rel_pkg
        if not unit_pkg_dir.is_dir():
            parent_unit_dir = unit_root / rel_pkg.parent
            grouped_matches = list(parent_unit_dir.glob(f"test_{rel_pkg.name}_*.py")) if parent_unit_dir.is_dir() else []
            if grouped_matches:
                continue
            violations.append(
                f"[parity] Missing unit test directory for package src/declusor/{rel_pkg.as_posix()}: expected tests/unit/{rel_pkg.as_posix()}"
            )
            continue

        if not (unit_pkg_dir / "test_init.py").is_file():
            violations.append(f"[parity] Missing package export test: tests/unit/{(rel_pkg / 'test_init.py').as_posix()}")

        for module_file in sorted(pkg_init.parent.glob("*.py")):
            if module_file.name.startswith("_"):
                continue

            stem = module_file.stem
            exact = unit_pkg_dir / f"test_{stem}.py"
            prefixed = list(unit_pkg_dir.glob(f"test_{stem}_*.py"))
            if not exact.is_file() and not prefixed:
                violations.append(
                    f"[parity] Missing unit test for src/declusor/{(rel_pkg / module_file.name).as_posix()}: "
                    f"expected tests/unit/{(rel_pkg / f'test_{stem}.py').as_posix()} (or test_{stem}_*.py)"
                )

    for test_file in sorted(unit_root.rglob("test_*.py")):
        rel_test = test_file.relative_to(unit_root)
        rel_pkg = rel_test.parent
        src_pkg_dir = src_root / rel_pkg

        if not src_pkg_dir.is_dir():
            violations.append(f"[parity] Orphaned unit test directory tests/unit/{rel_pkg.as_posix()}: no matching src/declusor/{rel_pkg.as_posix()}")
            continue

        if test_file.name == "test_init.py":
            if not (src_pkg_dir / "__init__.py").is_file():
                violations.append(f"[parity] Orphaned tests/unit/{rel_test.as_posix()}: no src/declusor/{(rel_pkg / '__init__.py').as_posix()}")
            continue

        test_stem = test_file.stem.removeprefix("test_")
        src_stems = {p.stem for p in src_pkg_dir.glob("*.py") if not p.name.startswith("_")}
        src_subpkgs = {p.name for p in src_pkg_dir.iterdir() if p.is_dir() and (p / "__init__.py").is_file()}
        valid_prefixes = src_stems | src_subpkgs

        if test_stem not in valid_prefixes and not any(test_stem.startswith(f"{prefix}_") for prefix in valid_prefixes):
            violations.append(
                f"[parity] Unmapped unit test tests/unit/{rel_test.as_posix()}: "
                f"does not match any module or subpackage in src/declusor/{rel_pkg.as_posix()}"
            )

    return violations
