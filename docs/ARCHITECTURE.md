# Declusor Architecture

Declusor is an interactive post-exploitation and command-and-control (C2) framework designed with clean architecture principles.

It emphasizes modularity, separation of concerns, and strict dependency inversion. Dependencies flow strictly downward and inward toward domain abstractions, ensuring testability, runtime safety, and seamless extensibility across an autonomous plugin ecosystem.

## Architectural Principles

### Dependency Inversion & Contract-First Design

- Higher-level layers and core infrastructure depend strictly on abstract domain contracts, never on concrete implementations.
- The domain layer defines formal interfaces, transport state machines, and session coordinators without framework or transport-specific logic.
- Transport mechanisms and agent runtimes implement these abstractions externally, preventing any coupling between the host engine and concrete protocols.

### Autonomous Plugin Self-Contention

- Plugins are fully autonomous packages maintained in independent source trees with individual packaging manifests, assets, and test suites.
- Each plugin encapsulates its own transport implementation, protocol profile, and bundled client assets (stagers, libraries, and payloads).
- Core framework code and host unit tests never import concrete plugin packages directly. All coupling is mediated through domain contracts and discovery mechanisms.

### Multi-Tier Dynamic Discovery & Validation Barriers

- The system discovers both **Implants** (`core.ImplantManager`) and **Transports** (`core.TransportManager`) dynamically at runtime across four source tiers in increasing order of precedence:
  1. **Built-in Workspace Packages**: Shipped repository packages under `plugins/implants/` and `plugins/transports/`.
  2. **Python Entry Points**: Standard distribution packages registered via PEP 621 entry points (`declusor.implants` and `declusor.transports`).
  3. **User Drop-in Directories**: Operator-local packages under `~/.declusor/implants/` and `~/.declusor/transports/`.
  4. **Explicit CLI Directories**: Custom directories supplied at startup via `--implant-dir` and `--transport-dir`.
- A strict validation barrier verifies candidate implants (`IImplantExtension`) and transports (`ITransportExtension`) against domain contracts prior to registration, preventing faulty third-party code from compromising runtime stability.

### Declarative Signal-Driven Flow Control

- Application controllers return explicit lifecycle signals (`CONTINUE`, `TERMINATE`) wrapped in structured result objects.
- Normal control flow is never driven by exceptions; domain exceptions represent exceptional errors and propagate to central handlers for deterministic reporting and process exit codes.

### Explicit Fail-Fast Dependency Injection

- `Application` and bootstrap factories (`create_terminal_application`) require explicit, non-`None` dependencies (`implant_manager`, `transport_manager`, `launcher_renderer`, `router`, `view`, `input_source`, `session_runner`; `transport_listener` may be omitted to delegate listener creation to the selected transport runtime).
- Concrete defaults are wired exclusively in `declusor.main.run()`, keeping lower layers deterministic and trivially testable.

### Dual-Channel Stream Isolation

- Console I/O strictly isolates raw binary streaming (`sys.stdout.buffer`) from formatted human-readable text output (`sys.stdout`).
- Presentation formatters and CLI drivers prevent binary corruption and ensure deterministic dual-stream assertion in automated test environments.

### First-Class Testing SDK & Mock-Free Verification

- Reusable test infrastructure is shipped as a first-class package within the project (`declusor.testing`) and lazily loaded from `declusor.__init__` (PEP 562) so production installations remain free of `pytest`.
- Tests rely on deterministic, fully-typed test doubles (`DummyView`, `DummyConnection`, `DummyTransport`, `MemoryTransport`, `DummyImplant`, `DummyTransportExtension`, `DummyRouter`, etc.) and automated contract conformance suites (`ImplantConformanceTestSuite`, `TransportConformanceTestSuite`) rather than fragile, untyped mock monkeypatching.
- The test suite is organized into 100% class-grouped suites (`class Test<Component><Aspect>:`) and executed across memory-isolated Python sessions.

## Layer Architecture & Dependency Model

Dependencies flow strictly downward from composition roots to foundational primitives:

```text
main (Composition Root)
  ├── app (Application Flavors & Bootstrap)
  ├── core (Infrastructure, Registries, Routing, Two-Pass Parser)
  ├── controller (Application Layer & Handlers)
  ├── command (Encapsulated Operations & DTOs)
  ├── presentation (Terminal REPL & Console View)
  └── contract (Domain Interfaces & State Machines)
        ├── util (Stateless Primitives & Helpers)
        └── config (Constants, Enums, Settings, Exceptions)

transport (Reusable TCP Primitives — consumed by external transports under plugins/transports/)
  └── contract / util / config
```

- **Composition Root & Application Bootstrap**
  - **`main`**: CLI entrypoint, argument parsing, error trapping, exit code mapping, and dynamic application execution.
    - _Depends on_: `app`, `core`, `presentation`, `contract`, `config`
  - **`app`**: Application flavors and bootstrap factories (e.g. `create_terminal_application`).
    - _Depends on_: `core`, `presentation`, `controller`, `contract`, `util`, `config` (zero direct imports of `declusor.transport`)
- **Presentation**
  - **`presentation`**: Terminal REPL interactive prompt loop, readline input source, autocomplete completer, and console view.
    - _Depends on_: `contract`, `util`, `config`
- **Application**
  - **`controller`**: Application flow handlers, request parsing, command DTO instantiation, and structured `ControllerResult` signal emission.
    - _Depends on_: `command`, `contract`, `util`, `config`
  - **`command`**: Encapsulated discrete operations via immutable, self-validating DTOs (`ExecuteCommand`, `UploadFile`, etc.).
    - _Depends on_: `contract`, `util`, `config`
- **Infrastructure & Transport**
  - **`core`**: Infrastructure services (`DeclusorParser`, `Router`, `ExtensionManager`, `ImplantManager`, `TransportManager`, `LauncherRenderer`, `Application`).
    - _Depends on_: `contract`, `controller`, `util`, `config`
  - **`transport`**: Reusable low-level TCP primitives (`SocketTransport`, `TcpListener`) consumed by autonomous transports under `plugins/transports/`.
    - _Depends on_: `contract`, `util`, `config`
- **Domain**
  - **`contract`**: Pure domain interfaces (`@abstractmethod`), protocol state machines (`IConnection`), stream contracts (`ITransport`, `ITransportListener`), and session coordinator (`SessionContext`).
    - _Depends on_: `config` (zero dependencies on `util` or implementation layers)
- **Foundations**
  - **`util`**: Pure, stateless helpers (encoding, framing, concurrency, security, storage, parsing) using generic `TypeVar` signatures.
    - _Depends on_: `config`
  - **`config`**: Foundation base centralizing domain exceptions (`DeclusorException`), operational enums (`OperationCode`, `LauncherKind`, `TargetRuntime`), settings, and paths.
    - _Depends on_: Standard library strictly (zero internal dependencies)
- **Ecosystem & Verification**
  - **`plugins/implants`**: Autonomous target-side implant packages (`shell_socket`, `py_socket`) implementing `contract.IImplantExtension`.
    - _Depends on_: `contract`, `core` (support helpers), `config`, `util`
  - **`plugins/transports`**: Autonomous wire-protocol packages (`tcp`, `xor`, `hmac`) implementing `contract.ITransportExtension`.
    - _Depends on_: `contract`, `core` (connector template store), `transport` (TCP primitives), `config`, `util`
  - **`testing`**: Public test harness supplying typed doubles and reusable conformance suites (lazily loaded via PEP 562).
    - _Depends on_: `contract`, `command`, `controller`, `presentation`, `core`, `config`, `util`

### Dependency Rules & Directional Invariants

| Source Layer (From)               | Target Layer (To)                                            | Permitted? | Rule                                                                          |
| :-------------------------------- | :----------------------------------------------------------- | :--------: | :---------------------------------------------------------------------------- |
| `main`                            | `app`, `core`, `presentation`, `contract`, `util`, `config`  |  **Yes**   | Composition root wires abstractions and managers without controllers/transports. |
| `app`                             | `core`, `controller`, `presentation`, `contract`, `util`, `config` | **Yes** | Application flavors compose managers, views, and controllers without transports. |
| `main`, `app`, `core`, `testing`  | `transport`                                                  |   **No**   | Core engine stays decoupled from physical TCP primitives and wire protocols.  |
| `controller`                      | `command`, `contract`, `util`, `config`                      |  **Yes**   | Controllers translate requests into commands and dispatch via domain session. |
| `command`, `core`, `presentation` | `contract`, `util`, `config`                                 |  **Yes**   | Components implement or consume domain interfaces.                            |
| `transport`                       | `contract`, `util`, `config`                                 |  **Yes**   | TCP primitives implement domain stream contracts and use base utilities.      |
| `contract`                        | `config`                                                     |  **Yes**   | Domain interfaces rely strictly on base exceptions, settings, and enums.      |
| `util`                            | `config`                                                     |  **Yes**   | Pure utilities depend only on base exceptions and constants.                  |
| `contract`                        | `util`                                                       |   **No**   | Domain abstractions must never depend on stateless utility helpers.           |
| `contract`                        | `core`, `transport`, `command`, `controller`, `presentation` |   **No**   | Domain abstractions must never depend on implementation layers.               |
| `transport`                       | `core`, `command`, `controller`, `presentation`, `main`      |   **No**   | Transport primitives must never depend on higher application layers.          |
| `src/declusor/`, `tests/`         | concrete packages in `plugins/implants/` or `plugins/transports/` | **No** | Host code and core tests must never import concrete extension packages.       |
| Production code                   | `testing`                                                    |   **No**   | Production packages must never depend on test infrastructure.                 |

## High-Level Layer Responsibilities

### Foundations (`config`, `util`)

- **Configuration Base (`config`)**: Sits at the root of the dependency tree with zero internal dependencies. Centralizes domain exceptions, operational enums, and base filesystem paths.
- **Stateless Primitives (`util`)**: Provides pure, defensive helpers for encoding, hashing, path sandboxing, cooperative thread pooling, and file storage validation. Uses structural generics to avoid importing domain contracts.

### Domain (`contract`)

- **Domain Abstractions**: Defines rigid interfaces for clients, runtimes, connections, commands, controllers, routers, consoles, and parsers.
- **State Machine Invariants**: Enforces strict lifecycle transitions (`CREATED` $\to$ `INITIALIZING` $\to$ `CONNECTED` $\to$ `CLOSED`) via `contract.ConnectionState` and framed streaming rules for remote transport sessions.
- **Session Coordinator**: Encapsulates active session dependencies (transport connection, operator console, asset file store) and coordinates command execution.

### Application (`command`, `controller`)

- **Command Operations (`command`)**: Encapsulates discrete remote tasks (command execution, script execution, file transfer, modular payload loading, interactive shell spawning) using immutable parameter objects with fail-fast validation.
- **Application Controllers (`controller`)**: Serves as the application orchestration layer. Parses user arguments, constructs commands, coordinates execution through the active session, and signals declarative lifecycle actions back to the view loop.

### Infrastructure & Transport Primitives (`core`, `transport`)

- **Infrastructure Services (`core`)**: Publishes official route registrations, composes them with implant route maps, manages two-pass contextual CLI parsing (`DeclusorParser`), enforces M × N session compatibility (`evaluate_session_compatibility` / `ensure_session_compatibility`), and drives 4-tier discovery for both `ImplantManager` and `TransportManager` via `ExtensionManager`.
- **Reusable TCP Primitives (`transport`)**: Provides low-level socket I/O (`SocketTransport`) and server listening (`TcpListener`) with deterministic exception translation. Concrete wire protocols (`tcp`, `xor`, `hmac`) live outside `src/declusor/` in autonomous packages under `plugins/transports/`.

### Presentation (`presentation`)

- **User Interface & Delivery**: Handles operator interaction, readline history, autocomplete, stream formatting, and the interactive REPL execution loop. Operates exclusively through domain contracts and controller action signals.

### Composition Root (`main`, `app`)

- **Application Bootstrap (`main`, `app`)**: Initializes the client registry, discovers plugins across all configured tiers, selects a plugin whose route map is composed by `core.Application`, and executes the active session via specialized application targets (`terminal`).
- **Top-Level Error Barrier**: Handles process arguments, captures domain exceptions, prints user-friendly diagnostic messages, and translates results into deterministic operating system exit codes.

### Ecosystem & Verification (`plugins`, `testing`)

- **Autonomous Implants & Transports (`plugins/implants/`, `plugins/transports/`)**: Self-contained packages implementing `IImplantExtension` and `ITransportExtension`, bundled with dedicated launchers, libraries, on-demand modules, wire protocol layers, and colocated test suites.
- **Public Testing SDK (`testing`)**: Lazily loaded via PEP 562 (`declusor.__init__`), supplying mock-free, deterministic doubles (`MemoryTransport`, `DummyTransport`, `DummyImplant`, `DummyTransportExtension`, `DummyView`, `DummyConnection`, etc.) and reusable conformance suites (`ImplantConformanceTestSuite`, `TransportConformanceTestSuite`).

## Extensible M × N Ecosystem (Implants × Transports)

Declusor decouples **what runs on the target** (**Implants**) from **how bytes travel over the wire** (**Transports**), enabling open M × N composition at runtime without modifying core code:

```mermaid
flowchart LR
    App["core.Application"] --> IM["ImplantManager\n(declusor.implants)"]
    App --> TM["TransportManager\n(declusor.transports)"]
    IM --> Imp["IImplantExtension\ntarget_runtime = 'python' | 'posix_sh'"]
    TM --> Tx["ITransportExtension\nsupported_target_runtimes"]
    Imp <--> Compat{"evaluate_session_compatibility()\nFail-Fast M x N Gate"}
    Tx <--> Compat
    Tx -- "render_client_connector(target_runtime)" --> Imp
    Tx -- "build_runtime() -> create_listener()" --> Wire["ITransport Channel"]
    Wire --> Conn["IImplantRuntime.create_connection(transport)"]
```

- **Capability Negotiation**: Every implant exposes its `ImplantCapabilities` (`target_runtime`, `supported_launcher_kinds`, `supported_transports`, `requires_binary_stream`) and every transport exposes its `TransportCapabilities` (`supported_runtimes` derived directly from its `templates/` via `ConnectorTemplateStore`, `binary_safe`, `supports_socket_upgrade`). Before binding any socket, `core.ensure_session_compatibility()` evaluates all invariants and raises `config.IncompatibleSessionError` with actionable compatible alternatives on mismatch. For a high-level overview, see the [Compatibility Guide](guides/compatibility.md).
- **Client Connector Injection**: The selected `ITransportExtension` renders target-side connector code via `ITransportRuntime.render_client_connector(target_runtime)` and passes it into `IImplantExtension.build_runtime(..., client_connector=...)`, keeping implants agnostic of concrete wire protocols (`tcp`, `xor`, `hmac`, or third-party transports).
- **Two-Pass Contextual CLI (`DeclusorParser`)**: Pass 1 parses `--implant-dir`, `--transport-dir`, `-i/--implant`, and `-t/--transport` so both managers discover extensions and register extension-specific CLI options before Pass 2 evaluates full arguments or renders contextual `--help`.

### Autonomous Plugin Package Structure

Plugins follow a standard source layout:

- **Package Manifest (`pyproject.toml`)**: Standalone configuration declaring package metadata, dependencies, and entry-point registration.
- **Source Tree (`src/declusor_<plugin_name>`)**: Implements the plugin contract, runtime adapter, transport state machine, protocol profile, and asset file store.
- **Bundled Assets (`assets/{launchers,libraries,modules}`)**: Embedded launchers (stagers), initialization libraries, and on-demand payloads (modules).
- **Test Suite (`tests/`)**: Dedicated unit and conformance tests isolated within the plugin directory.

### Asset Overlay Architecture

Plugins bundle default assets within their own directories. Operators can overlay custom stagers, libraries, or modular payloads at runtime without modifying plugin source code:

1. **Launchers (`assets/launchers`)**: One-line stager scripts rendered dynamically with connection host, port, and security tokens.
2. **Libraries (`assets/libraries`)**: Standard library scripts concatenated and evaluated in-memory during session initialization.
3. **Modules (`assets/modules`)**: On-demand operational scripts loaded dynamically during post-exploitation.

## Single-Socket Stager Micro-Framework

Declusor decouples initial client payload delivery from persistent session establishment via a two-stage single-socket micro-framework (`LauncherKind`):

- **Staged Mode (`LauncherKind.STAGED`, Default)**:
  - Generates an ultra-compact, transport-agnostic Stage 0 one-liner (Bash `/dev/tcp` or Python `socket.create_connection`) with zero transport-specific logic.
  - The Stage 0 stager connects back to the listening address and opens a raw TCP stream (FD 3 in Bash, or a raw socket in Python).
  - The Declusor engine accepts the raw connection and calls `implant_runtime.bootstrap_stage1(incoming_transport)` to stream the Stage 1 client script (which embeds `$DECLUSOR_TRANSPORT_CONNECTOR`) over the **same physical TCP socket**.
  - Stage 1 evaluates in-memory, inherits the open socket/FD, and executes `_connect(globals().get("_sock"))` while the server executes `transport_runtime.wrap_transport(incoming_transport)` and `active_transport.establish()`, upgrading the same connection to the configured wire transport (`tcp`, `xor`, `hmac`, etc.) without dropping or reconnecting.
- **Stageless Mode (`LauncherKind.STAGELESS`)**:
  - Compiles the full client transport, state machine, and initial protocol logic directly into a standalone self-contained launcher script.
  - Used in environments where second-stage delivery is prohibited by egress filtering or when single-shot monolithic payload injection is required.

## System Execution Flows

### End-to-End Operational Lifecycle

```mermaid
flowchart TD
    Start(["CLI Invocation: declusor &lt;host&gt; &lt;port&gt; -i &lt;implant&gt; -t &lt;transport&gt;"]) --> Discover["ImplantManager &amp; TransportManager: 4-Tier Discovery"]
    Discover --> Barrier{"Contract Validation &amp; M x N Compatibility"}
    Barrier -- Fails --> Reject["Raise Domain Error &amp; Exit"]
    Barrier -- Passes --> InitListener["ITransportRuntime: Bind &amp; Listen (ITransportListener)"]

    InitListener --> GenLauncher{"LauncherKind Check"}
    GenLauncher -- "STAGED (Default)" --> Stage0["Generate 1-Line Stage 0 Micro-Stager (Raw TCP)"]
    GenLauncher -- "STAGELESS" --> Stageless["Generate Monolithic Client (with injected connector)"]

    Stage0 --> Delivery["Deliver Launcher (Terminal / Clipboard / File)"]
    Stageless --> Delivery

    Delivery --> WaitConnect["ITransportListener: Accept Incoming Raw Channel"]
    TargetRemote["Remote Target: Execute Launcher"] -.->|TCP Connect| WaitConnect

    WaitConnect --> CheckStaged{"Is Staged Mode?"}
    CheckStaged -- Yes --> PushStage1["bootstrap_stage1(): Transmit Stage 1 Client (with connector) over Raw Channel"]
    PushStage1 --> EvalStage1["Target Evaluates Stage 1 &amp; Calls _connect(_sock)"]
    EvalStage1 --> WrapWire["wrap_transport() + establish()"]
    CheckStaged -- No --> WrapWire
    WrapWire --> Handshake["create_connection() + Handshake &amp; Push Libraries"]

    Handshake --> AckCheck{"Target ACK Valid?"}
    AckCheck -- No --> DropConn["Close Transport &amp; Terminate"]
    AckCheck -- Yes --> ReplInit["Initialize SessionContext &amp; Start Interactive REPL"]

    subgraph REPLLoop ["Interactive Session Loop"]
        Prompt["Operator: Input Command"] --> RouteLookup["Router: Resolve Command Controller"]
        RouteLookup --> ExecCmd["Controller: Dispatch Framed Command DTO"]
        ExecCmd --> StreamOutput["Stream Output Chunks to Presentation View"]
        StreamOutput --> CheckSignal{"Action Signal"}
        CheckSignal -- CONTINUE --> Prompt
        CheckSignal -- TERMINATE --> CleanExit["Close Transport &amp; Clean Exit"]
    end

    ReplInit --> REPLLoop
```

### Protocol Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant Main as Composition Root (main/app)
    participant Core as Discovery & Parser (core)
    participant Transport as Wire Transport (plugins/transports/)
    participant Implant as Client Implant (plugins/implants/)
    participant View as Presentation REPL (presentation)
    participant Controller as Controller & Command
    participant Remote as Remote Client Agent

    Operator->>Main: Launch CLI arguments (-i, -t)
    Main->>Core: Two-pass parse & 4-tier discovery
    Core->>Transport: Validate ITransportExtension & check M x N compatibility
    Core->>Implant: Validate IImplantExtension & inject client connector
    Core-->>Main: Configured implant & transport runtimes
    Main->>Transport: with listener: accept incoming channel
    Operator->>Remote: Deliver & execute Stage 0 launcher
    Remote->>Transport: Connect over wire protocol (TCP / XOR / HMAC)
    Transport-->>Main: Return ITransport channel
    opt Staged Mode (Default)
        Main->>Remote: Stream Stage 1 client script over open channel
        Remote->>Remote: Evaluate Stage 1 in-memory (reusing open channel)
    end
    Main->>Implant: runtime.create_connection(transport)
    Implant->>Remote: Initialize session & negotiate libraries (via transport)
    Remote-->>Implant: Acknowledge handshake (ACK sentinel)
    Main->>View: Start interactive REPL with SessionContext

    loop Interactive Session
        Operator->>View: Enter command line
        View->>Core: Lookup route in table
        Core-->>View: Controller handler
        View->>Controller: Dispatch request with SessionContext
        Controller->>Remote: Send framed command payload
        Remote-->>Controller: Stream chunked output
        Controller->>View: Output chunks to operator console
        Controller-->>View: Return ControllerResult(CONTINUE | TERMINATE)
    end

    View-->>Main: Exit requested or connection closed
    Main->>Implant: Close transport connection
    Main-->>Operator: Exit process with status code
```

## Architecture Quality & Safety Invariants

1. **Configured Strict Type Checking**: The codebase (core framework, native implants, transports, and test suites) is checked with the project's Mypy strict profile as part of `make check`. Explicit `Any`-related exceptions are recorded in `pyproject.toml`.
2. **Mock-Free Testing**: Internal and external tests use typed test doubles and conformance suites (`ImplantConformanceTestSuite`, `TransportConformanceTestSuite`), preventing test fragility caused by mock drift.
3. **Class-Based Test Suite Grouping**: All unit, integration, and e2e test files group test cases into intention-revealing test classes (`class Test<Component><Aspect>:`). Loose top-level test functions are strictly forbidden.
4. **Memory-Isolated Test Execution**: Automated testing executes across partitioned, memory-isolated processes (`make test TARGET=declusor`, `make test TARGET=implants`, and `make test TARGET=transports`), eliminating memory accumulation and container OOM risks.
5. **Dual-Channel Stream Isolation**: Complete physical separation of raw binary payloads (`sys.stdout.buffer`) from formatted console output (`sys.stdout`).
6. **Fail-Fast Validation**: Inputs, file paths, and plugin descriptors are validated at system boundaries before entering core execution paths.
7. **Sandboxed File Operations**: All filesystem interactions enforce path-traversal safeguards and extension constraints.
8. **Deterministic Contract-First Design**: Components communicate strictly through domain abstractions (`@abstractmethod`). Duck-typing and runtime reflection probing (`hasattr`/`getattr`) are eliminated in favor of explicit protocols and registration validation barriers.
9. **Exhaustive In-Code Documentation & Docstring Rhythm**: 100% of modules, classes, methods, and class attributes are documented with explicit docstrings (`"""..."""` placed directly under attribute declarations). Exactly one blank line separates closing docstring quotes from executable statements.
