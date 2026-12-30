# Contract Package

The **contract** package defines the pure domain interfaces (`@abstractmethod`), protocol state machines, and extension abstractions that decouple Declusor's core engine from concrete implants, transports, and presentation drivers.

> [!NOTE]
> This package depends only on the foundation base (`config`). It has zero dependencies on `util`, `core`, `command`, `controller`, `presentation`, `main`, or external `implants`/`transports`.

## Modules

| Module         | Responsibility                                                                                                                    |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `command`       | Abstract `ICommand` interface for discrete remote operations                                                                      |
| `compatibility` | Immutable capability descriptors (`ImplantCapabilities`, `TransportCapabilities`) and `CompatibilityReport`                       |
| `connection`   | Session connection protocol (`IConnection`) and lifecycle state machine (`ConnectionState`)                                       |
| `controller`   | Controller request/result DTOs and declarative action signals (`CONTINUE`, `TERMINATE`)                                           |
| `entry_point`  | Generic `IEntryPoint[T]` protocol for Python package entry point discovery                                                        |
| `extension`    | Shared `IExtension[T]` base contract with `contract_api_version`, metadata, and CLI option hooks                                  |
| `implant`      | Abstractions for autonomous implants (`IImplantExtension`, `IImplantRuntime`, `IImplantProcessor`)                                |
| `input_source` | Interactive operator input and readline adapter interfaces (`IInputSource`, `IReadlineAdapter`)                                   |
| `parser`       | Argument parser protocol (`IArgumentParser`) and typed option base (`ParsedArguments`)                                            |
| `renderer`     | Operation syntax renderer contract (`IOperationRenderer`)                                                                         |
| `router`       | Route table, registration metadata, and router interface (`IRouter`)                                                              |
| `session`      | M x N composition config (`SessionConfig`), active session context with optional implant/transport metadata, and `ISessionRunner` |
| `transport`    | Stream/listener interfaces (`ITransport`, `ITransportLayer`, `ITransportListener`) and `ITransportExtension`                      |
| `view`         | Dual-channel operator console view interface (`IView`) including output clearing (`clear`)                                        |

## Design Principles

1. **Zero Implementation Coupling**: contracts depend strictly on `config` and standard library types.
2. **Fail-Fast State Machines**: `IConnection` enforces valid lifecycle transitions (`CREATED` -> `INITIALIZING` -> `CONNECTED` -> `CLOSED`).
3. **Rigid Interface / Extensible Implementation**: autonomous implants in `plugins/implants/` and transports in `plugins/transports/` (or external packages) strictly adhere to `IImplantExtension` and `ITransportExtension`.
4. **Liskov Substitution**: any implant or transport conforming to its domain contract is drop-in replaceable and discoverable at runtime.

`IImplantExtension.routes` is a mapping from arbitrary route-name strings to `RouteRegistration` values. It allows implants to add routes and replace official registrations during application composition. The application owns protected `help`, `exit`, and `clear` routes.
