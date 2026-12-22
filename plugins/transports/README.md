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

## Connector Templates Convention

Target-side connector templates must never be hardcoded as multi-line string literals inside `transport.py`. Each transport package places its templates under `src/<pkg>/templates/*.tmpl` (e.g. `python_connector.py.tmpl`, `posix_sh_connector.sh.tmpl`) and loads them at runtime via `importlib.resources.files(__package__)`, ensuring `uv_build` embeds them into published wheels without triggering Ruff/Mypy false positives.

Python connectors must define `def _connect(sock=None):` so Stage 1 clients can wrap an already-connected socket handed off by a transport-agnostic Stage 0 stager (or dial a fresh TCP socket in stageless mode).

## Discovery Tiers

`core.TransportManager` discovers transports in increasing order of precedence:

1. Built-in workspace packages (`plugins/transports/`).
2. Installed Python Entry Points (`declusor.transports`).
3. User drop-in directory (`~/.declusor/transports/`).
4. Explicit CLI directories (`--transport-dir`).

## Creating a New Transport

Scaffold a contract-compliant transport skeleton with:

```bash
make new-transport NAME=my_wire
```

See the [Creating a Plugin Guide](../../docs/guides/creating-a-plugin.md) for a complete walkthrough.
