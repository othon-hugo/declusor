"""CLI entry point for ``python -m invariants``."""

import sys

from invariants import run_all_checks


def main() -> int:
    """Execute all repository invariant checks and return a POSIX exit code."""

    violations = run_all_checks()

    if violations:
        for violation in violations:
            print(violation, file=sys.stderr)
        print(f"\nFound {len(violations)} repository invariant violation(s).", file=sys.stderr)
        return 1

    print("All repository invariants passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
