# Repository Tooling (`tools/`)

The `tools/` directory contains Declusor's modular build system and zero-dependency quality checkers. Everything under `tools/` is development-only and excluded from published distributions.

## Modular Make System (`tools/make/`)

The root `Makefile` includes all domain-specific fragments in `tools/make/`:

| File         | Responsibility                                                                                                  |
| ------------ | --------------------------------------------------------------------------------------------------------------- |
| `config.mk`  | Default goal, tooling resolution (`uv`, `pytest`, `invariants`, `mdlint`, `scaffold`), paths, and `TARGET`/`IMPLANT`/`TRANSPORT` validation |
| `help.mk`    | Self-documenting `make help` renderer reading `##` comments across all Make fragments                           |
| `setup.mk`   | `install`, `install-shellcheck`, `install-hooks`, `uninstall-hooks`, `new-implant`, `new-transport`, `package`, and `clean` |
| `quality.mk` | `format`, `compile`, `check-invariants`, `lint-markdown`, `check-static`, and implant asset linting (ShellCheck + Ruff `ruff.toml`) |
| `test.mk`    | Memory-isolated `test` runner for unit, integration, E2E, `plugins/implants/`, and `plugins/transports/`        |
| `ci.mk`      | `check`, `verify-distributions`, `verify-release-tag`, `collect-release-assets`, `ci`, and `ci-fail`            |
| `labs.mk`    | Container lab orchestration (`labs-build`, `labs-run`, `labs-stop`, `labs-clean`, `labs-status`) over `labs/`   |

### Supported Targets & Selectors

- `TARGET`: `declusor` (default), `implants`, `implant-assets`, `transports`, or `all`.
- `IMPLANT`: optional filter when `TARGET=implants` or `TARGET=implant-assets` (e.g. `IMPLANT=py_socket`).
- `TRANSPORT`: optional filter when `TARGET=transports` (e.g. `TRANSPORT=hmac`).

## Quality & Verification Scripts (`tools/scripts/`)

Both scripts use only the Python standard library and are invoked exclusively via `make`:

- **`invariants`** (`make check-invariants`): enforces 1:1 `src/declusor/` ↔ `tests/unit/` parity, unidirectional layer import boundaries (including zero `declusor.transport` imports in `core`/`app`/`main`/`testing`), zero runtime dependencies, core-vs-extension isolation (`plugins/implants/` and `plugins/transports/`), class-based test grouping, package `README.md` structure, and the CI `make`-only rule.
- **`mdlint`** (`make lint-markdown`): validates relative Markdown links, fenced code blocks, top-level H1 headings, and EOF trailing newlines across all tracked `.md` files.
- **`scaffold`** (`make new-implant` / `make new-transport`): generates contract-compliant, conformance-tested skeleton packages for new implants and transports.
