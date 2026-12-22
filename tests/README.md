# Test Suite

Declusor maintains an automated 3-tier test pyramid (`unit`, `integration`, `e2e`) plus a dedicated static test-data directory (`tests/data/`), supported by the public testing SDK (`declusor.testing`).

## Architectural Structure

The core test suite is strictly isolated from concrete extension packages (`declusor_py_socket`, `declusor_shell_socket`, `declusor_transport_tcp`, `declusor_transport_xor`, `declusor_transport_hmac`):

```text
tests/
├── conftest.py              # Global pytest fixtures (tests_data_dir, test double reset)
├── data/                    # Static test data & synthetic drop-in extensions (validated by Ruff & Mypy)
│   ├── implants/            # Contract-compliant synthetic implants for integration/E2E tests
│   └── transports/          # Contract-compliant synthetic transports for integration/E2E tests
├── e2e/                     # Core CLI entry-point & subprocess E2E tests (@pytest.mark.e2e)
│   ├── conftest.py          # Subprocess CLI runner & automatic e2e marker hook
│   └── test_cli_lifecycle.py
├── integration/             # Multi-component core wiring & loopback TCP (@pytest.mark.integration)
│   ├── conftest.py          # In-memory app harness, loopback listener & automatic integration marker
│   ├── test_application_flow.py
│   ├── test_implant_discovery.py
│   ├── test_transport_discovery.py
│   └── test_transport_stack.py
└── unit/                    # 1:1 mirror of src/declusor/ by package and module
    ├── app/                 # Application bootstrap and terminal application factories
    ├── command/             # Encapsulated command operations, streaming loops, and immutable DTOs
    ├── config/              # Centralized domain exceptions, settings, paths, and operational enums
    ├── contract/            # Domain interfaces, state machines, and session context invariants
    ├── controller/          # Application handlers, request parsing, and ControllerResult signals
    ├── core/                # Infrastructure services, router, two-pass parser, implant & transport managers
    ├── main/                # Composition roots, CLI argument parsing, and dual-channel stream isolation
    ├── presentation/        # Readline input, formatting views, completers, and prompt loops
    ├── testing/             # Tests for the public testing SDK doubles, factories, and conformance suites
    ├── transport/           # Reusable low-level TCP primitives (SocketTransport, TcpListener)
    └── util/                # Shared utility functions, types, abstractions, and language helpers
```

Native implants and transports maintain colocated test suites within their autonomous package trees (`plugins/implants/<implant>/tests/` and `plugins/transports/<transport>/tests/`).

## Test Principles and Conventions

1. **1:1 Unit-Test Parity (`src/declusor/` ↔ `tests/unit/`)**: Every public package and module under `src/declusor/` mirrors into `tests/unit/` (enforced by `make check-invariants`):
   - `src/declusor/<pkg>/__init__.py` → `tests/unit/<pkg>/test_init.py`
   - `src/declusor/<pkg>/<module>.py` → `tests/unit/<pkg>/test_<module>.py` (or `test_<module>_<aspect>.py` when splitting large modules such as `parser.py` or `prompt.py`)
   - Every test file under `tests/unit/` must map back to an existing source module or subpackage (no orphaned or misspelled test filenames).
2. **Core-vs-Extension Test Isolation**: Core `tests/` must have **zero imports** of concrete implant or transport packages (`declusor_py_socket`, `declusor_shell_socket`, `declusor_transport_tcp`, `declusor_transport_xor`, `declusor_transport_hmac`). Extension-specific tests belong exclusively inside `plugins/implants/<implant>/tests/` and `plugins/transports/<transport>/tests/`.
3. **Externalized Static Test Data (`tests/data/`)**: Never embed multi-line synthetic Python modules or large fixtures as inline string literals inside test files. Place them as real files under `tests/data/` so Ruff and Mypy validate them automatically, and consume them via the `tests_data_dir` fixture.
4. **Class-Based Test Suite Grouping**: Every test file groups related test methods into cohesive classes (`class Test<Component><Aspect>:` or `class Test<UnitOfWork>:`). Loose top-level `def test_*` functions are strictly forbidden and rejected by `make check-invariants`.
5. **Typed Test Doubles over Fragile Mocks**: Contract boundaries (`IView`, `IInputSource`, `IConnection`, `ITransport`, `ITransportListener`, `ITransportExtension`, `IImplantProcessor`, `IImplantRuntime`, `IImplantExtension`, `IRouter`) are fulfilled by deterministic in-memory test doubles in `declusor.testing`. Unconstrained `MagicMock` setups and fragile monkeypatching are eliminated.
6. **Docstrings & Strict Static Typing**: Every `.py` file (production and test) must begin with a module docstring (`"""..."""`), and public classes, functions, methods, and `__init__` definitions must carry Google-style docstrings (enforced by Ruff `D100`–`D107`). Mypy strict mode enforces `disallow_any_explicit = true` across the entire repository.
7. **Controlled Resource Boundaries**: Unit tests use typed doubles and `tmp_path`. Loopback TCP integration tests (`tests/integration/test_transport_stack.py`) bind only to `127.0.0.1:0` and deterministically close sockets on teardown.
8. **Dual-Channel Stream Isolation**: Presentation and CLI composition tests strictly isolate raw binary byte streams (`sys.stdout.buffer`) from formatted text streams (`sys.stdout`), ensuring zero stream leakage across test runners.

## Coverage Ownership & Pytest Markers

| Behavior under test                                                          | Owning tier & marker          | Primary location / command                                           |
| :--------------------------------------------------------------------------- | :---------------------------- | :------------------------------------------------------------------- |
| Public package exports and import surfaces                                   | Unit (`unit`)                 | `tests/unit/<package>/test_init.py`; `make test TARGET=declusor`     |
| DTO validation, function branches, state transitions, and error translation  | Unit (`unit`)                 | `tests/unit/<package>/`; `make test TARGET=declusor`                 |
| Multi-component core wiring, loopback TCP stacks, and drop-in discovery      | Integration (`integration`)   | `tests/integration/`; `pytest tests -m integration`                  |
| Core CLI entry point (`python -m declusor`), argument parsing, exit codes    | E2E (`e2e`)                   | `tests/e2e/`; `pytest tests -m e2e`                                  |
| Implant-specific framing, assets, renderer, and native client E2E behavior   | Implant                       | `plugins/implants/<implant>/tests/`; `make test TARGET=implants`                  |
| Transport-specific wire framing, obfuscation, and mutual handshake behavior  | Transport                     | `plugins/transports/<transport>/tests/`; `make test TARGET=transports`            |
| Shared implant and transport contract requirements                           | Conformance                   | `test_conformance.py` subclasses `ImplantConformanceTestSuite` / `TransportConformanceTestSuite` |

Each test should have one primary behavior and one clear owner. Unit tests cover branches and local contracts; integration tests verify cross-layer core wiring and loopback transport stacks; E2E tests verify the real CLI boundary and exit codes; plugin suites cover implementation-specific protocol behavior.

## Testing SDK Catalog (`declusor.testing`)

The public testing SDK provides pre-registered fixtures and typed doubles:

| Test Double                                   | Purpose / Responsibility                                                                                                                     |
| :-------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------- |
| `DummyView`                                   | Simulates presentation output; captures `messages`, `errors`, `warnings`, `info`, and `binary_data`.                                         |
| `DummyInputSource`                            | Simulates operator input queues and command reading; tracks prompt history and simulates EOF.                                                |
| `DummyConnection`                             | Full state machine (`CREATED` -> `CONNECTED` -> `CLOSED`); records written frames and streams incoming chunks.                               |
| `DummyOperationRenderer`                      | Simulates target opcode rendering (`EXEC_COMMAND`, `EXEC_CODE`, `LOAD_MODULE`).                                                              |
| `DummyImplantFileStore`                       | In-memory file, standard library, and module store (`IImplantProcessor`) for implant asset staging.                                          |
| `DummyImplantRuntime`                         | Deterministic connection creation (`IImplantRuntime`) injecting configured test doubles.                                                     |
| `DummyImplant`                                | Self-contained test implant conforming to `IImplantExtension` for discovery and wiring tests.                                                |
| `DummyTransportRuntime`                       | Deterministic in-memory transport runtime (`ITransportRuntime`) producing `MemoryTransportListener` instances.                               |
| `DummyTransportExtension`                     | Self-contained test transport conforming to `ITransportExtension` for M × N discovery and compatibility tests.                               |
| `DummyRouter`                                 | `core.Router` subclass recording `locate()` calls and supporting route help overrides.                                                       |
| `DummySocket`                                 | In-memory byte buffers simulating socket send/recv without OS network binding.                                                               |
| `DummyTransport`                              | In-memory `ITransport` implementation recording transmitted byte frames and simulating establish/read/write errors.                          |
| `MemoryTransport` & `MemoryTransportListener` | Connected duplex in-memory transport pair and listener for physical transport testing.                                                       |
| `DummyApplication`                            | In-memory `core.Application` double recording `run_calls` and simulating run errors.                                                         |
| `DummyEntryPoint`                             | Generic `IEntryPoint[T]` double returning `target` or raising `load_error` for extension discovery tests.                                    |
| `DummyTransportLayer`                         | Composable `ITransportLayer` decorator with optional `read_transform`/`write_transform` callbacks and call tracking.                         |
| `ImplantConformanceTestSuite`                 | Reusable conformance harness asserting implant metadata, parser configuration, config builder, validation barrier, and runtime creation.     |
| `TransportConformanceTestSuite`               | Reusable conformance harness asserting transport metadata, target runtimes, client connector rendering, and runtime listener creation.       |
| `assert_python_connector_roundtrip`           | Loopback verifier exercising both stageless and socket-upgrade Python transport connector snippets against the server transport runtime.     |

## Running the Tests (Memory-Isolated Sessions)

To prevent process memory saturation and OOM crashes during test execution, tests are partitioned into isolated sessions executed via `make`:

```bash
# Full quality check (formatting, linting + docstrings, typing, invariants, and isolated tests)
make check

# Run static checks and repository invariants only (no tests)
make check-static TARGET=declusor
make check-invariants

# Run all core test tiers sequentially (unit -> integration -> e2e)
make test TARGET=declusor

# Filter by pytest marker
.venv/bin/pytest tests -m integration -v
.venv/bin/pytest tests -m e2e -v
.venv/bin/pytest tests -m "not e2e" -v

# Run autonomous implant and transport tests across all colocated packages
make test TARGET=implants
make test TARGET=implants IMPLANT=shell_socket
make test TARGET=implants IMPLANT=py_socket
make test TARGET=transports
make test TARGET=transports TRANSPORT=hmac
```
