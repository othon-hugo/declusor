# Contributing to Declusor

Thank you for your interest in contributing to **Declusor**! Whether you are fixing a typo, adding a post-exploitation module, building a new transport/implant plugin, or improving the core engine, this guide helps you get started quickly and safely.

## Quickstart (5 Minutes)

Get a working local environment and run the verification suite in four commands:

```bash
git clone https://github.com/othonhugo/declusor.git
cd declusor
make install TARGET=all   # Installs Declusor, dev tools, and all built-in plugins
make install-hooks        # Optional: runs fast static checks automatically before commits
make check                # Runs Ruff, Mypy strict, invariants, mdlint, and core tests
```

> [!TIP]
> Prefer a zero-setup browser or container environment? Open this repository in **GitHub Codespaces** or **VS Code Dev Containers** — `.devcontainer/devcontainer.json` pre-installs Python 3.12, `uv`, `shellcheck`, GNU Make, and all workspace plugins automatically.

## Where to Start (Good First Contributions)

If you are new to the codebase, these areas have clear boundaries and fast feedback loops:

1. **Documentation & Guides (`docs/`, `README.md`)**: Clarify operational workflows, add examples, or improve protocol docs. Verified with `make lint-markdown`.
2. **Post-Exploitation Modules (`plugins/implants/*/assets/modules/`)**: Add self-contained discovery or utility modules for `shell_socket` or `py_socket`. Verified with `make check TARGET=implant-assets`.
3. **New Transports & Implants (`plugins/transports/`, `plugins/implants/`)**: Scaffold a contract-compliant plugin with `make new-transport NAME=<name>` or `make new-implant NAME=<name>` — see the step-by-step [Creating a Plugin Guide](guides/creating-a-plugin.md).
4. **Unit & Integration Tests (`tests/`, `declusor.testing`)**: Expand edge-case coverage using deterministic typed doubles instead of mocks.
5. **Training Labs (`labs/`)**: Improve or add containerized target scenarios under `labs/`.

## Architectural Overview & Boundaries

Declusor is architected around clean, decoupled layers with strict unidirectional downwards dependency flow:

```text
main (Composition Root)
  ├── app (Application Flavors & Bootstrap)
  ├── core (Infrastructure, Registries, Routing, Parser)
  ├── presentation (Terminal REPL & Console View)
  ├── contract (Domain Interfaces & State Machines)
  │     └── config (Constants, Enums, Settings, Exceptions)
  └── util (Stateless Primitives & Helpers) -> config

controller -> command, contract, util, config
transport (Reusable TCP Primitives) -> contract, util, config
```

### Foundations

1. **`config` (Foundation Base)**:
    - Zero dependencies on any other package in `declusor`.
    - Centralizes domain exceptions (`DeclusorException`), operational enums (`OperationCode`, `LauncherKind`, `TargetRuntime`), paths, and settings.
2. **`util` (Stateless Primitives & Helpers)**:
    - Depends only on `config` and standard library primitives.
    - Pure, stateless helpers (encoding, concurrency, security, storage, parsing) with zero domain knowledge.
    - Uses generic `TypeVar` annotations instead of importing contracts from higher layers.

### Domain

3. **`contract` (Domain Interfaces & State Machines)**:
    - Depends strictly on `config` and standard library primitives (zero dependency on `util` or higher layers).
    - Pure interfaces (`@abstractmethod`), state machines (`IConnection`, `ConnectionState`), controller signals (`ControllerAction`), stream contracts (`ITransport`, `ITransportListener`), and session coordinators (`SessionContext`).
    - Zero dependencies on implementation packages (`core`, `transport`, `command`, `controller`, `presentation`, `app`, `main`, or `plugins`).

### Physical Transport Primitives

4. **`transport` (Reusable TCP Primitives)**:
    - Depends only on `contract`, `util`, and `config`.
    - Encapsulates reusable physical TCP byte-stream primitives (`SocketTransport`, `TcpListener`) consumed by autonomous transport packages under `plugins/transports/`.
    - Never imported directly by `core`, `app`, `main`, `controller`, `command`, or `testing`.

### Application

5. **`command` (Command Operations & Immutable DTOs)**:
    - Depends on `contract`, `util`, and `config`.
    - Encapsulates discrete executable operations via immutable, self-validating DTOs (`ExecuteCommandDTO`, `ExecuteFileDTO`, etc.).
    - Decoupled from runtime transport mechanics and operator terminal I/O.
6. **`controller` (Application Handlers & Lifecycle Signals)**:
    - Depends on `command`, `contract`, `util`, and `config`.
    - Thin application handlers that parse requests, construct command DTOs, and coordinate dispatching via `SessionContext.execute()`.
    - Emits structured `ControllerResult(action=ControllerAction.CONTINUE | TERMINATE)` lifecycle signals instead of control-flow exceptions.

### Infrastructure & Presentation

7. **`core` (Infrastructure Services, Routing & Parser)**:
    - Implements infrastructure contracts defined in `contract` (`Router`, `DeclusorParser`, `ImplantManager`, `Application`).
    - Manages dynamic multi-tier plugin discovery and enforces contract validation barriers.
8. **`presentation` (User Interface & Terminal REPL)**:
    - Depends on `contract`, `util`, and `config`.
    - Manages interactive terminal REPL loops (`PromptLoop`), readline input (`TerminalInputSource`), autocompletion, and stream formatting (`TerminalView`).
    - Communicates with controllers exclusively through route dispatching and lifecycle signals.

### Bootstrap & Composition Root

9. **`app` (Application Flavors & Bootstrap)**:
    - Assembles application targets (e.g. `terminal`) by composing `core`, `presentation`, and `controller`.
    - Exposes clean bootstrap factories (`create_terminal_application`) with explicit, fail-fast dependency injection (`implant_manager`, `transport_manager`, `launcher_renderer`, `router`, `view`, `input_source`, `session_runner`; `transport_listener` is optional). Production defaults are constructed exclusively in `declusor.main`.
10. **`main` (Composition Root)**:
    - The sole layer aware of all system components.
    - Discovers plugins, wires routers, injects dependencies, and bootstraps application lifecycles.
    - Traps unhandled errors, isolates dual-channel streams (`stdout` vs `stderr`), and maps to deterministic exit codes.

### Testing SDK & Autonomous Plugins

11. **`testing` (Public Testing SDK)**:
    - Published test harness supplying deterministic, fully-typed test doubles and fixtures.
    - Provides reusable conformance suites (`ImplantConformanceTestSuite`) to verify contract invariants.
    - Replaces unconstrained `MagicMock` sprawl with contract-compliant in-memory implementations.
12. **`plugins` (Autonomous Packages)**:
    - Independent, self-contained packages residing in `plugins/implants/<implant_name>/` and `plugins/transports/<transport_name>/` outside the core application loop.
    - Strictly implement domain contracts (`IImplantExtension`, `IImplantRuntime`, `IImplantProcessor`, `IOperationRenderer`).
    - Bundle their own isolated stager templates, standard libraries (`assets/libraries/`), and colocated test suites.

## Development Setup

### Prerequisites

- **Python 3.12+**
- **uv** (recommended high-performance package and project manager)
- **Make** (GNU Make for standardized execution workflows)
- **Pytest** (test suite runner and assertion harness)
- **Mypy** (strict static type analysis)
- **Ruff** (high-speed linter and code formatter)

### Setting up the Environment

```bash
# Clone the repository
git clone https://github.com/othonhugo/declusor.git
cd declusor

# Option A: Fast setup using uv (Recommended)
make install TARGET=all
make install-hooks

# Option B: Manual setup using python3 venv + pip
python3 -m venv .venv
source .venv/bin/activate
make install TARGET=all
```

## Coding Standards & Invariants

### Namespace Imports & Typing Discipline

Always import external package namespaces directly rather than destructuring individual symbols across layers.

However, never import the namespace of the package the code itself resides in—within the same package, deconstruct internal modules using relative imports:

```python
# CORRECT: Clean namespace qualification for external packages
from declusor import command, config, contract, core, presentation, util

session = contract.SessionContext(...)
cmd = command.ExecuteCommand(dto)

# CORRECT: Deconstruct when inside the same package (e.g. inside declusor/contract/)
from .connection import ConnectionState
from .session import SessionContext
```

```python
# FORBIDDEN: Importing own package namespace from within that package
# (e.g. inside src/declusor/contract/implant.py)
from declusor import contract


class MyPlugin(contract.IImplantExtension[contract.ParsedArguments]): ...


# FORBIDDEN: Destructuring separated symbols across external layers
from declusor.testing import DummyView, DummyConnection
from declusor.presentation import PromptLoop
from declusor.core.application import Application
```

#### Type Hints & `TYPE_CHECKING`

Always guard imports under `if TYPE_CHECKING:` when symbols or types are required **exclusively for type annotations/hints** to prevent circular dependencies and unnecessary runtime overhead:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse
    from declusor import contract
    from .abstract import AbstractExample
```

### Canonical Domain Exceptions

All domain exceptions live in `declusor.config` and are imported via the `config` namespace (e.g. `config.ParserError`, `config.CommandError`, `config.IncompatibleSessionError`). Subpackages do not maintain redundant exception re-exports.

### Module & Public Docstrings (`D100`–`D107`)

Every `.py` file across `src/`, `tests/`, and `tools/` must start with a concise module docstring (`"""..."""`) explaining the module's responsibility. All public packages, classes, functions, methods, and `__init__` definitions must carry Google-style docstrings.

These rules are enforced automatically by Ruff (`D100`, `D101`, `D102`, `D103`, `D104`, `D107` with `convention = "google"` in `pyproject.toml`).

### Explicit Fail-Fast Dependency Injection

Components outside `declusor.main` must never hide implicit default collaborator fallbacks:

- **Prohibited**: Constructing concrete defaults (`Router()`, `TerminalView()`, `TcpListener(...)`, etc.) inside `core` or `app` constructors/factories.
- **Required**: Accept collaborators explicitly, reject `None` immediately with `TypeError` in `__init__`, and compose production defaults solely inside the `declusor.main` composition root.

### Class Attribute Docstrings

Every class-level attribute declaration must carry its own explicit docstring placed immediately beneath the attribute statement:

```python
class DeclusorParser:
    """Command line argument parser for Declusor."""

    default_program_name: Final = "declusor"
    """Standard binary executable invocation name."""

    description: Final = "Reverse-shell framework and payload delivery handler."
    """CLI help banner overview text."""
```

### Docstring Rhythm (Blank Line Separation)

Never glue docstrings directly to executable code. Always insert exactly one blank line between the closing triple quotes (`"""`) of a docstring and the first line of code inside functions, methods, and nested controllers:

```python
# CORRECT
def test_something() -> None:
    """Verify that something works as expected."""

    result = compute()
    assert result is True
```

```python
# FORBIDDEN (glued docstring)
def test_something() -> None:
    """Verify that something works as expected."""
    result = compute()
    assert result is True
```

### Deterministic Contract Design & Zero Duck-Typing

All component capabilities and interfaces must be declared on explicit domain contracts (`@abstractmethod` in `declusor.contract`):

- **Prohibited**: Runtime reflection probing with `hasattr()`, `getattr()`, or `setattr()` to inspect capabilities dynamically.
- **Required**: Static type safety through explicit interfaces verified at registration barriers (`ImplantManager`, `Router`) and checked under the configured Mypy strict profile.

### Package README Documentation

Every package directory must maintain a `README.md` containing at least:

1. `# <Package Name>`: Top-level section with the package name followed by a concise description of the package's role, dependencies, and architectural context.
2. `## Modules`: A markdown table with columns `Module` and `Responsibility` documenting every module in the package without empty rows.
3. `## Design Principles`: A numbered list detailing the design rationale and architectural guarantees of that layer.

### Strict Static Typing

- All production and test code must carry complete, precise type annotations.
- `make check` must pass with zero errors under the configured Mypy strict profile. Explicit `Any`-related exceptions are documented in `pyproject.toml`.
- Never use untyped `Any` where a generic `TypeVar`, `Protocol`, or explicit union can be defined.

## Testing Guidelines

### 3-Tier Test Pyramid & Pytest Markers

The core test suite under `tests/` is partitioned into three explicit tiers with strict pytest markers (`--strict-markers` in `pyproject.toml`):

- **`tests/unit/` (`unit`)**: Isolated single-module tests using typed doubles from `declusor.testing`.
- **`tests/integration/` (`integration`)**: Multi-component core wiring (in-memory harnesses and loopback `127.0.0.1:0` TCP transport stacks).
- **`tests/e2e/` (`e2e`)**: Core CLI entry-point and subprocess black-box tests (`python -m declusor` and `main.run`).

### 1:1 Unit-Test Parity (`src/declusor/` ↔ `tests/unit/`)

Every public package and module under `src/declusor/` must mirror into `tests/unit/` (enforced automatically by `make check-invariants`):

- `src/declusor/<pkg>/__init__.py` → `tests/unit/<pkg>/test_init.py`
- `src/declusor/<pkg>/<module>.py` → `tests/unit/<pkg>/test_<module>.py` (or `test_<module>_<aspect>.py` when splitting large modules such as `parser.py` or `prompt.py`)
- Every test file in `tests/unit/` must map back to an existing source module or subpackage — orphaned or misspelled test filenames fail CI.

### Core-vs-Plugin Isolation & Static Test Data (`tests/data/`)

- **Zero Concrete Plugin Imports**: Core `tests/` must never import concrete extension packages (`declusor_py_socket`, `declusor_shell_socket`, `declusor_transport_tcp`, `declusor_transport_xor`, `declusor_transport_hmac`). Extension-specific tests live exclusively under `plugins/implants/<implant>/tests/` and `plugins/transports/<transport>/tests/`.
- **Externalized Static Test Data**: Never embed multi-line synthetic Python modules or large fixtures as inline string literals inside test files. Store them as real, Ruff- and Mypy-validated files under `tests/data/` (e.g., `tests/data/implants/synthetic_implant/implant.py`) and load them via the global `tests_data_dir` fixture.

### Class-Based Test Suite Grouping

All test cases across unit, integration, and e2e test suites **must** be organized into cohesive, intention-revealing test classes:

- Group tests by unit under test, operation, or lifecycle phase (`class Test<Component><Aspect>:` or `class Test<UnitOfWork>:`).
- Every test method inside a test class must accept `self`, return `None`, and follow the naming standard:
  `def test_<action>__<condition>__<expected_outcome>(self) -> None:`
- Loose top-level test functions are strictly forbidden.

```python
from declusor import testing


class TestTerminalViewOutput:
    """Verify output formatting and semantic level filtering."""

    def test_view_write__binary_payload__flushes_raw_buffer(self, dummy_view: testing.DummyView) -> None:
        """Ensure raw binary output writes directly to buffer without text transformation."""

        dummy_view.write_binary_data(b"frame_data\n")
        assert dummy_view.binary_data == [b"frame_data\n"]
```

### Mock-Free Deterministic Test Doubles

Do **not** use unconstrained `unittest.mock.MagicMock` or fragile monkeypatching to satisfy core contracts. Use the typed doubles provided by `declusor.testing`:

- `testing.DummyView`: Simulates output presentation, capturing messages, errors, warnings, info, success, and binary data.
- `testing.DummyInputSource`: Simulates operator input queues and command reading.
- `testing.DummyConnection`: Full state machine (`CREATED` -> `CONNECTED` -> `CLOSED`), frame recording, and chunk streaming.
- `testing.DummyOperationRenderer`: Script rendering and command formatting.
- `testing.DummyImplantFileStore`: In-memory file, library, and module streaming (`IImplantProcessor`).
- `testing.DummyImplantRuntime`: Deterministic connection creation (`IImplantRuntime`).
- `testing.DummyImplant`: Self-contained implant for discovery and registration tests (`IImplantExtension`).
- `testing.DummyTransportRuntime` & `testing.DummyTransportExtension`: Self-contained transport extension and runtime doubles (`ITransportExtension`, `ITransportRuntime`).
- `testing.DummyRouter`: Route inspection, usage docs, and deterministic dispatching.
- `testing.DummySocket`: In-memory byte buffers simulating socket send/recv without OS network binding.
- `testing.DummyTransport`: In-memory `ITransport` implementation recording frames and handling closed state.
- `testing.MemoryTransport` & `testing.MemoryTransportListener`: Complete in-memory transport pair and listener for physical transport testing.
- `testing.DummyApplication`: In-memory CLI execution double tracking `parse` and `run` calls.
- `testing.DummyEntryPoint`: Generic `IEntryPoint[T]` double supporting `target` or `load_error`.
- `testing.DummyTransportLayer`: Composable `ITransportLayer` double with optional `read_transform`/`write_transform`.
- `testing.make_dummy_implant` / `testing.make_dummy_transport` / `testing.create_implant_filesystem`: Declarative test factories with subclass isolation.
- `testing.assert_python_connector_roundtrip`: Shared loopback round-trip verifier for both stageless and socket-upgrade Python transport connectors.

Standard pytest fixtures are pre-registered via `pytest_plugins = ["declusor.testing.pytest_plugin"]`.

### Memory-Isolated Test Execution

Executing all 1,300+ tests in a single monolithic `pytest` command process accumulates imported module namespaces, in-memory caches, dynamic plugin bytecode, and fixture lifecycles, causing process memory saturation and container OOM crashes.

Always execute tests using partitioned sessions:

- `make test TARGET=declusor`: Runs component-level unit, integration (`tests/integration/`), and core CLI E2E (`tests/e2e/`) tests in separate processes.
- `make check-invariants`: Verifies 1:1 `src/declusor/` ↔ `tests/unit/` parity, zero concrete plugin imports in `tests/`, unidirectional layer import boundaries, class-based test grouping, and package `README.md` module table sync.
- Static test data (synthetic plugins, multi-line payloads) must live as real files in `tests/data/` rather than inline string literals inside test modules.
- `make test TARGET=implants`: Runs autonomous implant tests in isolated processes.
- `make test TARGET=transports`: Runs autonomous transport tests in isolated processes.
- `make test TARGET=all`: Runs all host, implant, and transport test suites.
- Granular iterative testing: `.venv/bin/pytest tests/unit/<package_name> -v`.

### CLI & Dual-Channel Stream Isolation

When testing CLI composition roots (`main(argv)`), always use dual-stream redirection (`contextlib.redirect_stdout` and `contextlib.redirect_stderr`) to isolate terminal output, verify error messages deterministically, and prevent stream leakage across test runners.

### Colocated Plugin Tests & Conformance

Native implant tests live inside `plugins/implants/<implant_name>/tests/` and must verify contract compliance by subclassing `testing.ImplantConformanceTestSuite` (see [Contract Conformance Testing](#contract-conformance-testing) below).

## Plugin Authoring Guide

All plugins must follow the autonomous package layout:

```text
plugins/implants/<implant_name>/
├── pyproject.toml               # Standalone package metadata & entry point
├── README.md                    # Plugin documentation
├── PROTOCOL.md                  # Wire protocol and framing specification
├── src/
│   └── declusor_<plugin_name>/
│       ├── __init__.py          # Exports: __all__ = ["<PluginClass>"]
│       ├── implant.py           # Implements IImplantExtension, IImplantRuntime, and IImplantProcessor
│       ├── connection.py        # Implements IConnection
│       └── renderer.py          # Implements IOperationRenderer
├── assets/                      # Bundled stagers and libraries
│   ├── launchers/               # Bootstrap stagers
│   ├── libraries/               # Standard library files sent during session handshake
│   └── modules/                 # On-demand discovery/execution modules
└── tests/                       # Dedicated unit & conformance test suite
    ├── conftest.py
    └── test_conformance.py
```

### Entry Point Declaration

Register the implant in `plugins/implants/<implant_name>/pyproject.toml`:

```toml
[project]
name = "declusor-<plugin_name>"
version = "<major>.<minor>.<patch>"
dependencies = ["declusor>=0.3.1"]

[project.entry-points."declusor.implants"]
<plugin_name> = "declusor_<plugin_name>:<PluginClass>"
```

### Stager & Client Asset Requirements

Every plugin supporting client execution must provide two launcher assets in `assets/launchers/`:

1. **Stage 0 Micro-Stager (`<plugin_name>_stager.<ext>`)**: A compact one-liner (~85-95 bytes for shell, ~330-345 bytes for Python 3.6+) that establishes a connection back to the listener and reads Stage 1 payload directly from the open socket into memory.
2. **Stage 1 Client (`<plugin_name>_client.<ext>`)**: Monolithic client script pushed over the open socket in staged mode, or delivered directly in stageless mode (`-K stageless`).

### Contract Conformance Testing

Every implant must implement contract conformance tests by inheriting from `testing.ImplantConformanceTestSuite`:

```python
import pytest

from declusor import contract, testing
from declusor_my_implant import MyImplant, MyImplantConfig


class TestMyImplantConformance(testing.ImplantConformanceTestSuite[MyImplantConfig]):
    @pytest.fixture
    def implant_class(self) -> type[contract.IImplantExtension[MyImplantConfig]]:
        return MyImplant
```

## Transport Authoring Guide

Autonomous wire transports follow a symmetric package layout under `plugins/transports/<transport_name>/`:

```text
plugins/transports/<transport_name>/
├── pyproject.toml                       # Standalone package metadata & declusor.transports entry point
├── README.md                            # Transport documentation
├── src/
│   └── declusor_transport_<name>/
│       ├── __init__.py                  # Exports: __all__ = ["<TransportExtensionClass>"]
│       ├── transport.py                 # Implements ITransportExtension & ITransportRuntime
│       ├── layer.py                     # Optional ITransportLayer stream framing/obfuscation/auth
│       └── templates/                   # Embedded target-side connector templates (*.tmpl)
│           ├── python_connector.py.tmpl # Must define _connect(sock=None)
│           └── posix_sh_connector.sh.tmpl
└── tests/
    └── test_conformance.py              # Inherits from testing.TransportConformanceTestSuite
```

> [!IMPORTANT]
> Never hardcode multi-line connector templates as inline string literals in `transport.py`. Store them under `src/declusor_transport_<name>/templates/*.tmpl` and load them via `importlib.resources.files(__package__)` so they are cleanly embedded in built wheels without linter/type-checker false positives.

Register the transport in `plugins/transports/<transport_name>/pyproject.toml`:

```toml
[project]
name = "declusor-transport-<name>"
version = "<major>.<minor>.<patch>"
dependencies = ["declusor>=0.3.1"]

[project.entry-points."declusor.transports"]
<name> = "declusor_transport_<name>:<TransportExtensionClass>"
```

Every transport must verify contract compliance by subclassing `testing.TransportConformanceTestSuite`:

```python
import pytest

from declusor import contract, testing
from declusor_transport_my import MyTransportConfig, MyTransportExtension


class TestMyTransportConformance(testing.TransportConformanceTestSuite[MyTransportConfig]):
    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[MyTransportConfig]]:
        return MyTransportExtension
```

## Repository Tooling & CI Architecture

### Modular `Makefile` (`tools/make/`)

The root `Makefile` is strictly a pure **includer** (`include tools/make/*.mk`) — never add target recipes or variables directly to it. All build, quality, test, and lab targets are organized by domain under `tools/make/`:

- `tools/make/config.mk` — `.DEFAULT_GOAL`, tooling resolution (`UV`, `EXEC`, `PYTEST_EXEC`, `INVARIANTS_EXEC`, `MDLINT_EXEC`), paths, and `TARGET`/`IMPLANT`/`TRANSPORT` validation (must always be included first for parse-time `ifeq` evaluation).
- `tools/make/help.mk` — self-documenting `make help` parser reading `$(MAKEFILE_LIST)`.
- `tools/make/setup.mk` — `install`, `install-shellcheck`, `package`, `clean`.
- `tools/make/quality.mk` — `format`, `compile`, `check-invariants`, `lint-markdown`, `check-static`.
- `tools/make/test.mk` — `test` (`unit` → `integration` → `e2e` and plugin suites).
- `tools/make/ci.mk` — `check`, `verify-distributions`, `verify-release-tag`, `collect-release-assets`, `ci`, `ci-fail`.
- `tools/make/labs.mk` — container lab orchestration (delegates to the standalone `labs/Makefile`).

Each `.mk` file declares its own `.PHONY:` targets locally and documents public targets with `##` comments so `make help` stays up to date automatically.

### Dev-Only Invariant Checker (`tools/scripts/invariants/`)

Repository invariants are enforced by the stdlib-only package `tools/scripts/invariants/` (`PYTHONPATH=tools/scripts python -m invariants`, invoked via `make check-invariants`). It is configured strictly in the development sections of `pyproject.toml` (`[tool.mypy]`, `[tool.pytest.ini_options]`, `[tool.pyright]`) and is never included in `[project.scripts]` or built distributions.

It checks eight invariants automatically:

1. 1:1 prefix-based unit-test parity (`src/declusor/` ↔ `tests/unit/`).
2. Zero concrete plugin imports inside core `tests/`.
3. Unidirectional layer import boundaries across all 11 layers (`config`, `util`, `contract`, `transport`, `command`, `presentation`, `controller`, `core`, `app`, `main`, `testing`), flagging any unregistered subpackage.
4. Zero self-package namespace imports (`from declusor import <own_pkg>`).
5. Zero external runtime dependencies in `pyproject.toml` and `src/declusor/` (outside `testing/`).
6. Class-based test grouping (no loose top-level `def test_*` functions).
7. Package `README.md` structure and `## Modules` table coverage.
8. CI `make`-only rule across all `run:` steps in `.github/workflows/*.yml`.

### Zero-Dependency Markdown Linter (`tools/scripts/mdlint/`)

Documentation quality is enforced by the stdlib-only package `tools/scripts/mdlint/` (`PYTHONPATH=tools/scripts python -m mdlint`, invoked via `make lint-markdown` and included in `make check-static`). It validates relative file links, fenced code block closure and language tags, top-level H1 headings, and EOF trailing newlines across all tracked `.md` files.

### CI `make`-Only Rule (`.github/workflows/ci.yml`)

Every `run:` step in `.github/workflows/ci.yml` **must** invoke a `make` target (`make install`, `make check-static TARGET=declusor`, `make test TARGET=declusor`, `make verify-distributions`, etc.) — never raw shell or Python commands. This guarantees identical execution locally and in CI.

## Verification & Quality Gates

Before opening a pull request or submitting code, ensure that all quality gates pass using the project `Makefile`:

```bash
# Discover all available Make targets and examples
make help

# Run the complete verification suite (formatting, lint + docstrings, Mypy strict, compile, invariants, and tests)
make check

# Run non-test QA checks (formatting, lint + docstrings, type, compile, markdown, and repository invariants)
make check-static
make check-invariants
make lint-markdown

# Formatting and verification targets
make format                             # Automatically format code and apply safe fixes
make check TARGET=declusor              # Run static checks, invariants, and unit/integration/e2e tests
make check-static TARGET=declusor       # Run static checks and invariants only
make test TARGET=declusor               # Run unit, integration, and e2e test tiers sequentially
make compile                            # Verify bytecode compilation across src, tests, and tools
make verify-distributions               # Install built wheels in an isolated venv and verify plugin discovery
make ci                                 # Run full local CI pipeline (check TARGET=all + package TARGET=all)

# Filter core tests by pytest marker
.venv/bin/pytest tests -m integration -v
.venv/bin/pytest tests -m e2e -v
.venv/bin/pytest tests -m "not e2e" -v

# Implant verification targets
make check TARGET=implants IMPLANT=<implant_name>           # Full check for a specific implant
make check-static TARGET=implants IMPLANT=<implant_name>    # Non-test QA checks for a specific implant
make check TARGET=implant-assets IMPLANT=<implant_name>     # Validate implant assets
make check-static TARGET=implant-assets IMPLANT=<implant_name>  # Validate assets without running tests
make test TARGET=implants IMPLANT=<implant_name>            # Run tests for a specific implant
make test TARGET=implants                                   # Run tests across all implants

# Transport verification targets
make check TARGET=transports TRANSPORT=<transport_name>     # Full check for a specific transport
make check-static TARGET=transports TRANSPORT=<transport_name>  # Non-test QA checks for a specific transport
make test TARGET=transports TRANSPORT=<transport_name>      # Run tests for a specific transport
make test TARGET=transports                                 # Run tests across all transports
```

## Git Workflow & Commit Guidelines

### Branching Strategy

Create dedicated topic branches from `unstable` using descriptive prefix naming, and open all pull requests targeting the **`unstable`** branch (do not open PRs directly against `main`):

- `feat/<feature-name>`: New capabilities or functional additions
- `fix/<bug-name>`: Defect repairs or bug resolutions
- `refactor/<target>`: Structural code improvements preserving behavior
- `test/<target>`: Test doubles, conformance suites, or coverage additions
- `docs/<topic>`: Documentation, architectural guides, or design updates

### Conventional Commits

Commit messages must follow the [Conventional Commits](https://www.conventionalcommits.org/) specification:

```text
<type>(<scope>): <summary in imperative mood, lower-case>

[optional body explaining non-obvious architectural choices or rationale]

[optional footer(s), e.g. BREAKING CHANGE or issue references]
```

- **Types**: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`
- **Scopes**: Must align with architectural boundaries: `app`, `command`, `config`, `contract`, `controller`, `core`, `main`, `presentation`, `testing`, `transport`, `util`, `plugins`, `tools`, `ci`
- **Summary**: Concise, imperative, present-tense without trailing periods (e.g. "add", "refactor", "enforce", not "added" or "adds")

#### Examples

- `feat(plugins): standardize autonomous plugin packages with src-layout and entry points`
- `refactor(contract): decouple domain interfaces from stateless util primitives`
- `fix(core): reject unregistered plugin commands during CLI parse phase`
- `test(py_socket): add conformance suite verification against IImplantExtension contracts`
- `docs(contributing): clarify namespace import invariants and TYPE_CHECKING guardrails`

### Pull Request Expectations

Every pull request submitted to Declusor must target the **`unstable`** branch and adhere to the following principles:

1. **Focused Scope & Atomic Changes**:
    - Keep pull requests small and focused on a single concern, feature, or bug fix.
    - Avoid bundling unrelated refactorings or cosmetic cleanups into feature branches.

2. **Architectural & Invariant Compliance**:
    - Respect strict unidirectional dependency flow across all architectural boundaries (`Foundations`, `Domain`, `Application`, `Infrastructure`, `Presentation`, `Composition Root`).
    - Honor namespace import rules: never import the package's own namespace internally, and guard hint-only dependencies with `if TYPE_CHECKING:`.

3. **Rigorous Test Coverage & Quality Gates**:
    - Accompany new features, bug fixes, and plugin additions with dedicated tests.
    - Use reusable test doubles from `testing` rather than uncontrolled `MagicMock` patches.
    - For transport plugins, implement and pass the `TransportConformanceTestSuite` (and `ImplantConformanceTestSuite` for implant plugins).
    - Ensure the entire verification gate (`make check`) passes with zero warnings or errors.

4. **Self-Documenting Context & Clarity**:
    - Provide a clear PR description explaining the **why** behind changes, architectural trade-offs, and verification commands executed.
    - Update relevant documentation (`README.md`, layer guides, or API docstrings) in lockstep with code modifications.

### Pre-Submission Checklist

Before opening or requesting review on a pull request:

- [ ] `make check` and `make check-invariants` execute cleanly (formatting, Ruff lint + `D100`–`D107` docstrings, Mypy strict, 1:1 unit-test parity, layer boundaries, and all tests pass).
- [ ] New components strictly conform to their layer's dependency invariants and explicit fail-fast DI (defaults only in `declusor.main`).
- [ ] Static test data and synthetic plugins live in `tests/data/` with zero concrete plugin imports in core `tests/`.
- [ ] Any CI workflow change in `.github/workflows/ci.yml` invokes exclusively `make` targets, and new Make targets live in `tools/make/*.mk`.
- [ ] Any added or modified implant or transport plugin passes `ImplantConformanceTestSuite` / `TransportConformanceTestSuite`.
- [ ] Commit history is cleanly rebased against `unstable`, the pull request targets `unstable`, and commits strictly follow Conventional Commits.
- [ ] Documentation, package `README.md` module tables, and inline docstrings (with proper blank line rhythm) are updated.
