# Declusor Transports

This directory contains built-in autonomous wire transport packages shipped with Declusor.

Each transport is an independent Python package implementing `contract.ITransportExtension` and registering under the `declusor.transports` entry point group:

```toml
[project.entry-points."declusor.transports"]
my_transport = "declusor_transport_my:MyTransportExtension"
```

## Built-in Transports

| Transport | Package                   | Supported Target Runtimes | Description                                                      |
| --------- | ------------------------- | ------------------------- | ---------------------------------------------------------------- |
| `tcp`     | `declusor-transport-tcp`  | `python`, `posix_sh`      | Plain bidirectional TCP byte-stream transport                    |
| `xor`     | `declusor-transport-xor`  | `python`                  | Repeating-key symmetric XOR stream obfuscation over TCP          |
| `hmac`    | `declusor-transport-hmac` | `python`                  | Mutual HMAC-SHA256 authenticated and framed transport over TCP   |

## Discovery Tiers

`core.TransportManager` discovers transports in increasing order of precedence:

1. Built-in workspace packages (`plugins/transports/`).
2. Installed Python Entry Points (`declusor.transports`).
3. User drop-in directory (`~/.declusor/transports/`).
4. Explicit CLI directories (`--transport-dir`).
