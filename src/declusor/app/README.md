# App Package

The **app** package provides concrete application bootstrap factories for Declusor target flavors.

> [!NOTE]
> Base application lifecycle and orchestration live in `core.application`. Production defaults for runtime collaborators are composed exclusively at the `declusor.main` composition root.

## Modules

| Module     | Responsibility                                                                        |
| ---------- | ------------------------------------------------------------------------------------- |
| `terminal` | Interactive terminal application bootstrap factory (`create_terminal_application`)    |

## Design Principles

1. **Concrete Target Isolation**: encapsulates target-specific bootstrap wiring away from generic core services.
2. **Explicit Fail-Fast Dependency Injection**: `create_terminal_application` requires explicit, non-`None` collaborators (`router`, `view`, `input_source`, `session_runner`, `plugin_manager`, `launcher_renderer`, `transport_listener`) rather than hiding implicit defaults.
3. **Extensible Topology**: designed for modular growth where new application targets (e.g. headless scripts, API daemons) can be introduced as sibling modules without modifying existing workflows.
