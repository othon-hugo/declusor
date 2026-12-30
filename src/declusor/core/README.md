# Core Infrastructure Package

The **core** package provides Declusor's infrastructure services: the M x N application lifecycle coordinator, multi-tier implant and transport discovery registries, two-pass CLI argument parser, launcher delivery renderer, and command router.

> [!NOTE]
> Depends only on `config`, `util`, `contract`, and `controller` — zero imports of `declusor.transport` or concrete implant/transport packages.

## Modules

| Module            | Responsibility                                                                               |
| ----------------- | -------------------------------------------------------------------------------------------- |
| `application`       | M x N lifecycle coordinator composing `ImplantManager`, `TransportManager`, and sessions     |
| `compatibility`     | Unified M x N capability evaluator (`evaluate_session_compatibility`, `ensure_session_compatibility`) |
| `extension`         | Generic `ExtensionRegistry` and 4-tier `ExtensionManager` discovery bases                    |
| `implant`         | `ImplantRegistry` and 4-tier `ImplantManager` discovery engine with contract validation      |
| `launcher`        | `LauncherRenderer` delivering staged/stageless scripts to terminal, clipboard, or file       |
| `parser`          | Two-pass `DeclusorParser` supporting dynamic implant and transport option groups             |
| `router`          | Interactive command `Router` resolving command tokens to controller handlers                 |
| `routes`          | Protected core route registrations and extension route validation helpers                    |
| `transport`         | `TransportRegistry` and 4-tier `TransportManager` discovery engine with contract validation  |

## Design Principles

1. **Strict Dependency Inversion**: core operates exclusively on `IImplantExtension` and `ITransportExtension` contracts.
2. **Validation Barriers**: malformed external implants or transports are rejected before registration.
3. **Single Runtime Ownership**: `Application.run()` creates one `ITransportRuntime` per session and manages listener teardown deterministically.
4. **Contextual CLI Help**: two-pass parsing discovers extension directories before registering extension option groups and handling `--help`.
