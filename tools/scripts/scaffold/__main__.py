"""CLI entry point for Declusor's zero-dependency plugin scaffolder."""

import argparse
import sys
from pathlib import Path

from .generator import scaffold_implant, scaffold_transport


def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for plugin scaffolding."""

    parser = argparse.ArgumentParser(
        prog="python -m scaffold",
        description="Scaffold a contract-compliant Declusor implant or transport plugin.",
    )
    subparsers = parser.add_subparsers(dest="kind", required=True)

    for kind in ("implant", "transport"):
        sub = subparsers.add_parser(kind, help=f"Scaffold a new {kind} plugin package.")
        sub.add_argument("--name", required=True, help="Lowercase snake_case plugin name (e.g. my_plugin).")
        sub.add_argument(
            "--out-dir",
            type=Path,
            default=None,
            help=f"Parent directory for the generated package (default: plugins/{kind}s).",
        )
        sub.add_argument(
            "--force",
            action="store_true",
            help="Overwrite an existing target directory if present.",
        )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the plugin scaffolder CLI."""

    args = _build_parser().parse_args(argv)

    try:
        if args.kind == "implant":
            created = scaffold_implant(args.name, out_dir=args.out_dir, force=args.force)
        else:
            created = scaffold_transport(args.name, out_dir=args.out_dir, force=args.force)
    except (ValueError, FileExistsError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"Created {args.kind} plugin skeleton at: {created}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
