# Declusor Implants

This directory contains built-in autonomous client implant packages shipped with Declusor.

Each implant is an independent Python package implementing `contract.IImplantExtension` and registering under the `declusor.implants` entry point group:

```toml
[project.entry-points."declusor.implants"]
my_implant = "declusor_my_implant:MyImplant"
```

## Built-in Implants

| Implant        | Package                 | Target Runtime | Description                                                               |
| -------------- | ----------------------- | -------------- | ------------------------------------------------------------------------- |
| `shell_socket` | `declusor-shell-socket` | `posix_sh`     | Bash reverse-shell implant operating over FD 3 with nonce-delimited framing |
| `py_socket`    | `declusor-py-socket`    | `python`       | Cross-platform Python TLV implant with in-memory bytecode/source execution |

## Discovery Tiers

`core.ImplantManager` discovers implants in increasing order of precedence:

1. Built-in workspace packages (`plugins/implants/`).
2. Installed Python Entry Points (`declusor.implants`).
3. User drop-in directory (`~/.declusor/implants/`).
4. Explicit CLI directories (`--implant-dir`).

## Creating a New Implant

Scaffold a contract-compliant implant skeleton with:

```bash
make new-implant NAME=my_agent
```

See the [Creating a Plugin Guide](../../docs/guides/creating-a-plugin.md) for a complete walkthrough.
