# SDK Package

The **sdk** package exposes Declusor's public plugin authoring helpers without coupling external implants or transports to internal `declusor.core` infrastructure.

> [!NOTE]
> Depends only on `config`, `util`, `contract`, and `controller` — plugins should import helpers from `declusor.sdk` instead of `declusor.core`.

## Modules

| Module      | Responsibility                                                                                                 |
| ----------- | -------------------------------------------------------------------------------------------------------------- |
| `implant`   | Reusable `AssetProcessor`, `BaseOperationRenderer`, `ALL_OPERATION_CODES`, and `validate_implant_launchers`    |
| `protocol`  | Neutral `OK:<payload>` / `ERR:<reason>` status envelope constants, formatters, and parser                      |
| `routes`    | Canonical `OFFICIAL_ROUTES` table with declarative positional `completion_modes`                               |
| `transport` | Lazy `ConnectorTemplateStore` discovering and rendering transport `templates/*.tmpl` (`brace` or `dollar`)     |

## Design Principles

1. **Stable Plugin Surface**: isolates third-party extensions from internal changes in `core`, `app`, and `main`.
2. **Lazy Validation**: `ConnectorTemplateStore` defers discovery until accessed so import time never crashes.
3. **Explicit Opt-In Safety**: `BaseOperationRenderer` defaults `_supported_operations` to empty and validates Base64/shebang compatibility.
4. **Neutral Envelopes**: `OK:` / `ERR:` protocol primitives keep commands completely decoupled from concrete implant error strings.
