# Contributing to Declusor

Thank you for your interest in contributing to **Declusor**! This document provides the architectural principles, quality standards, coding invariants, and workflows required to contribute effectively to this repository.

## Architectural Overview & Boundaries

Declusor is architected around clean, decoupled layers with strict unidirectional downwards dependency flow:

```text
main (Composition Root)
  ├── app (Application Flavors & Bootstrap)
  ├── core (Infrastructure, Registries, Routing, Parser)
  ├── transport (Physical Transports, Listeners, Decorators)
  ├── controller (Application Layer & Handlers)
  ├── command (Encapsulated Operations & DTOs)
  ├── presentation (Terminal REPL & Console View)
  └── contract (Domain Interfaces & State Machines)
        ├── util (Stateless Primitives & Helpers)
        └── config (Constants, Enums, Settings, Exceptions)
```

### Foundations

1. **`config` (Foundation Base)**:
   - Zero dependencies on any other package in `declusor`.
   - Centralizes domain exceptions (`DeclusorException`), operational enums (`OperationCode`, `ConnectionState`, `ControllerAction`), paths, and settings.
2. **`util` (Stateless Primitives & Helpers)**:
   - Depends only on `config` and standard library primitives.
   - Pure, stateless helpers (encoding, network, concurrency, security, storage) with zero domain knowledge.
   - Uses generic `TypeVar` annotations instead of importing contracts from higher layers.

### Domain

3. **`contract` (Domain Interfaces & State Machines)**:
   - Depends strictly on `config` and `util`.
   - Pure interfaces (`@abstractmethod`), state machines (`IConnection`), stream contracts (`ITransport`, `ITransportListener`), and session coordinators (`SessionContext`).
   - Zero dependencies on implementation packages (`core`, `transport`, `command`, `controller`, `presentation`, `app`, `main`, or `plugins`).

### Physical Transport

4. **`transport` (Physical Transports, Listeners & Composable Decorators)**:
   - Depends only on `contract`, `util`, and `config`.
   - Encapsulates physical byte-stream I/O (`SocketTransport`, `TcpListener`) and composable decorators (`XorTransport`, `TransportPipeline`).
   - Completely isolates OS network mechanics from session-layer protocols.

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
   - Implements infrastructure contracts defined in `contract` (`Router`, `DeclusorParser`, `PluginManager`, `Application`).
   - Manages dynamic multi-tier plugin discovery and enforces contract validation barriers.
8. **`presentation` (User Interface & Terminal REPL)**:
   - Depends on `contract`, `util`, and `config`.
   - Manages interactive terminal REPL loops (`PromptLoop`), readline input (`TerminalInputSource`), autocompletion, and stream formatting (`TerminalView`).
   - Communicates with controllers exclusively through route dispatching and lifecycle signals.

### Bootstrap & Composition Root

9. **`app` (Application Flavors & Bootstrap)**:
   - Assembles application targets (e.g. `terminal`) by composing `core`, `transport`, `presentation`, and `controller`.
   - Exposes clean bootstrap factories (`create_terminal_application`) with fine-grained dependency injection (`listener_factory`, `launcher_renderer`).
10. **`main` (Composition Root)**:
    - The sole layer aware of all system components.
    - Discovers plugins, wires routers, injects dependencies, and bootstraps application lifecycles.
    - Traps unhandled errors, isolates dual-channel streams (`stdout` vs `stderr`), and maps to deterministic exit codes.

### Testing SDK & Autonomous Plugins

11. **`testing` (Public Testing SDK)**:
    - Published test harness supplying deterministic, fully-typed test doubles and fixtures.
    - Provides reusable conformance suites (`PluginConformanceTestSuite`) to verify contract invariants.
    - Replaces unconstrained `MagicMock` sprawl with contract-compliant in-memory implementations.
12. **`plugins` (Autonomous Packages)**:
    - Independent, self-contained packages residing in `plugins/<plugin_name>/` outside the core application loop.
    - Strictly implement domain contracts (`IPluginExtension`, `IPluginRuntime`, `IPluginProcessor`, `IOperationRenderer`).
    - Bundle their own isolated stager templates, helper libraries, and colocated test suites.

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
make install

# Option B: Manual setup using python3 venv + pip
python3 -m venv .venv

source .venv/bin/activate

pip install -e ".[dev,testing]"
pip install -e plugins/shell_socket
pip install -e plugins/py_socket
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
from .state import ConnectionState
from .session import SessionContext
```

```python
# FORBIDDEN: Importing own package namespace from within that package
# (e.g. inside src/declusor/contract/plugin.py)
from declusor import contract


class MyPlugin(contract.IPluginExtension[contract.ParsedArguments]): ...


# FORBIDDEN: Destructuring separated symbols across external layers
from declusor.testing import DummyView, DummyConnection
from declusor.presentation import PromptLoop
from declusor.main.application import Application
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

### Exception Re-exports

Each subpackage re-exports its respective domain exceptions from `declusor.config` within its `__init__.py` and in `__all__`.

When handling or raising layer-specific errors, consumers can import them directly from the relevant package namespace (e.g. `core.ParserError`, `command.CommandError`).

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
- **Required**: Static type safety through explicit interfaces verified at registration barriers (`PluginManager`, `Router`) and checked under the configured Mypy strict profile.

### Package README Documentation

Every package directory must maintain a `README.md` containing at least:

1. `# <Package Name>`: Top-level section with the package name followed by a concise description of the package's role, dependencies, and architectural context.
2. `## Modules`: A markdown table with columns `Module` and `Responsibility` documenting every module in the package without empty rows.
3. `## Design Principles`: A numbered list detailing the design rationale and architectural guarantees of that layer.

### Strict Static Typing

- All production and test code must carry complete, precise type annotations.
- `make check` must pass with zero errors under the configured Mypy strict profile. Explicit `Any`-related exceptions are documented in `pyproject.toml`.
- Never use untyped `Any` where a generic `TypeVar`, `Protocol`, or explicit union can be defined.

### Dynamic Signature Introspection

When composing or delegating to application, listener, or transport factories that accept optional keyword arguments (such as `listener_factory` or `launcher_renderer`), dynamically inspect the factory's parameters using `inspect.signature`:

```python
import inspect

# CORRECT: Introspecting factory parameters dynamically
params = inspect.signature(factory).parameters
kwargs: dict[str, object] = {}
if "listener_factory" in params:
    kwargs["listener_factory"] = custom_listener_factory
app = factory(transport, **kwargs)
```

```python
# FORBIDDEN: Fragile try-except TypeError dispatching
try:
    app = factory(transport, listener_factory=custom_listener_factory)
except TypeError:
    # Danger: This catches and masks genuine TypeErrors raised INSIDE the factory!
    app = factory(transport)
```

## Testing Guidelines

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

        dummy_view.write_binary(b"frame_data\n")
        assert dummy_view.binary_data == [b"frame_data\n"]
```

### Mock-Free Deterministic Test Doubles

Do **not** use unconstrained `unittest.mock.MagicMock` or fragile monkeypatching to satisfy core contracts. Use the typed doubles provided by `declusor.testing`:

- `testing.DummyView`: Simulates output presentation, capturing messages, errors, warnings, info, success, and binary data.
- `testing.DummyInputSource`: Simulates operator input queues and command reading.
- `testing.DummyConnection`: Full state machine (`CREATED` -> `CONNECTED` -> `CLOSED`), frame recording, and chunk streaming.
- `testing.DummyOperationRenderer`: Script rendering and command formatting.
- `testing.DummyPluginFileStore`: In-memory file, library, and module streaming.
- `testing.DummyPluginRuntime`: Deterministic connection creation.
- `testing.DummyPlugin`: Self-contained plugin for discovery and registration tests.
- `testing.DummyRouter`: Route inspection, usage docs, and deterministic dispatching.
- `testing.DummySocket`: In-memory byte buffers simulating socket send/recv without OS network binding.
- `testing.DummyTransport`: In-memory `ITransport` implementation recording frames and handling closed state.
- `testing.MemoryTransport` & `testing.MemoryTransportListener`: Complete in-memory transport pair and listener for physical transport testing.
- `testing.DummyApplication`: In-memory CLI execution double tracking `parse` and `run` calls.

Standard pytest fixtures are pre-registered via `pytest_plugins = ["declusor.testing.pytest_plugin"]`.

### Memory-Isolated Test Execution

Executing all 1,300+ tests in a single monolithic `pytest` command process accumulates imported module namespaces, in-memory caches, dynamic plugin bytecode, and fixture lifecycles, causing process memory saturation and container OOM crashes.

Always execute tests using partitioned sessions:

- `make test TARGET=declusor`: Runs component-level unit and E2E tests in separate processes.
- `make test TARGET=plugins`: Runs autonomous plugin tests in isolated processes.
- `make test TARGET=all`: Runs all host and plugin test suites.
- Granular iterative testing: `.venv/bin/pytest tests/unit/<package_name> -v`.

### CLI & Dual-Channel Stream Isolation

When testing CLI composition roots (`main(argv)`), always use dual-stream redirection (`contextlib.redirect_stdout` and `contextlib.redirect_stderr`) to isolate terminal output, verify error messages deterministically, and prevent stream leakage across test runners.

### Colocated Plugin Tests & Conformance

Native plugin tests live inside `plugins/<plugin_name>/tests/`.

Every client plugin must implement contract conformance tests by inheriting from `testing.PluginConformanceTestSuite`:

```python
from declusor import testing
from declusor_my_plugin import MyPlugin


class TestMyPluginConformance(testing.PluginConformanceTestSuite):
    plugin_class = MyPlugin
```

## Plugin Authoring Guide

All plugins must follow the autonomous package layout:

```text
plugins/<plugin_name>/
├── pyproject.toml               # Standalone package metadata & entry point
├── README.md                    # Plugin documentation
├── src/
│   └── declusor_<plugin_name>/
│       ├── __init__.py          # Exports: __all__ = ["<PluginClass>"]
│       ├── plugin.py            # Implements IPluginExtension, IPluginRuntime, and IPluginProcessor
│       └── connection.py        # Implements IConnection and IOperationRenderer
├── assets/                      # Bundled stagers and libraries
│   ├── launchers/               # Bootstrap stagers
│   ├── helpers/                 # Library files sent during session handshake
│   └── modules/                 # On-demand discovery/execution modules
└── tests/                       # Dedicated unit & conformance test suite
    ├── conftest.py
    └── test_conformance.py
```

### Entry Point Declaration

Register the plugin in `plugins/<plugin_name>/pyproject.toml`:

```toml
[project]
name = "declusor-<plugin_name>"
version = "<major>.<minor>.<patch>"
dependencies = ["declusor>=0.3.1"]

[project.entry-points."declusor.plugins"]
<plugin_name> = "declusor_<plugin_name>:<PluginClass>"
```

### Stager & Client Asset Requirements

Every plugin supporting client execution must provide two launcher assets in `assets/launchers/`:

1. **Stage 0 Micro-Stager (`<plugin_name>_stager.<ext>`)**: A compact one-liner (~85 characters for shell, ~135 characters for Python) that establishes a connection back to the listener and reads Stage 1 payload directly from the open socket into memory.
2. **Stage 1 Client (`<plugin_name>_client.<ext>`)**: Monolithic client script pushed over the open socket in staged mode, or delivered directly in stageless mode (`-K stageless`).

### Contract Conformance Testing

Every plugin must implement contract conformance tests by inheriting from `testing.PluginConformanceTestSuite`:

```python
from declusor import testing
from declusor_my_plugin import MyPlugin


class TestMyPluginConformance(testing.PluginConformanceTestSuite):
    plugin_class = MyPlugin
```

## Verification & Quality Gates

Before opening a pull request or submitting code, ensure that all quality gates pass using the project `Makefile`:

```bash
# Run the complete verification suite (formatting check, linting, configured Mypy strict profile, and tests)
make check

# Run non-test QA checks (formatting, lint, type, and compile)
make check-static

# Formatting and verification targets
make format                             # Automatically format code and apply safe fixes
make check TARGET=declusor              # Run formatting, lint, type, compile, and test checks
make check-static TARGET=declusor       # Run formatting, lint, type, and compile checks only
make test                               # Run all unit, integration, and conformance tests
make compile                            # Verify bytecode compilation across src, tests, and plugins

# Plugin verification targets
make check TARGET=plugins PLUGIN=<plugin_name>  # Full check for a specific plugin
make check-static TARGET=plugins PLUGIN=<plugin_name>  # Non-test QA checks for a specific plugin
make check TARGET=plugin-assets PLUGIN=<plugin_name>  # Validate plugin assets
make check-static TARGET=plugin-assets PLUGIN=<plugin_name>  # Validate assets without running tests
make test TARGET=plugins PLUGIN=<plugin_name>   # Run tests for a specific plugin
make test TARGET=plugins                # Run tests across all plugins
```

## Git Workflow & Commit Guidelines

### Branching Strategy

Create dedicated topic branches from `main` using descriptive prefix naming:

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
- **Scopes**: Must align with architectural boundaries: `contract`, `core`, `presentation`, `controller`, `command`, `config`, `util`, `plugins`, `testing`, `main`
- **Summary**: Concise, imperative, present-tense without trailing periods (e.g. "add", "refactor", "enforce", not "added" or "adds")

#### Examples

- `feat(plugins): standardize autonomous plugin packages with src-layout and entry points`
- `refactor(contract): decouple domain interfaces from stateless util primitives`
- `fix(core): reject unregistered plugin commands during CLI parse phase`
- `test(py_socket): add conformance suite verification against IPluginExtension contracts`
- `docs(contributing): clarify namespace import invariants and TYPE_CHECKING guardrails`

### Pull Request Expectations

Every pull request submitted to Declusor must adhere to the following principles:

1. **Focused Scope & Atomic Changes**:
   - Keep pull requests small and focused on a single concern, feature, or bug fix.
   - Avoid bundling unrelated refactorings or cosmetic cleanups into feature branches.

2. **Architectural & Invariant Compliance**:
   - Respect strict unidirectional dependency flow across all architectural boundaries (`Foundations`, `Domain`, `Application`, `Infrastructure`, `Presentation`, `Composition Root`).
   - Honor namespace import rules: never import the package's own namespace internally, and guard hint-only dependencies with `if TYPE_CHECKING:`.

3. **Rigorous Test Coverage & Quality Gates**:
   - Accompany new features, bug fixes, and plugin additions with dedicated tests.
   - Use reusable test doubles from `testing` rather than uncontrolled `MagicMock` patches.
   - For transport plugins, implement and pass the `PluginConformanceTestSuite`.
   - Ensure the entire verification gate (`make check`) passes with zero warnings or errors.

4. **Self-Documenting Context & Clarity**:
   - Provide a clear PR description explaining the **why** behind changes, architectural trade-offs, and verification commands executed.
   - Update relevant documentation (`README.md`, layer guides, or API docstrings) in lockstep with code modifications.

### Pre-Submission Checklist

Before opening or requesting review on a pull request:

- [ ] `make check` executes cleanly (code formatting, Ruff linting, configured Mypy strict profile, and all tests pass).
- [ ] New components strictly conform to their layer's dependency and import invariants.
- [ ] Any added or modified plugin passes `PluginConformanceTestSuite`.
- [ ] Commit history is cleanly rebased against `main` and strictly follows Conventional Commits.
- [ ] Documentation and inline docstrings (with proper blank line rhythm) are updated.
