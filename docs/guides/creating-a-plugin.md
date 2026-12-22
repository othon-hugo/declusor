# Creating a Plugin (Implant or Transport)

Declusor is designed so you can build, test, and load new **Transports** and
**Implants** without modifying a single line of the core framework.

This guide walks you through scaffolding a contract-compliant plugin, verifying
it against Declusor's conformance suites, and loading it dynamically at runtime.

## Prerequisites

Make sure your local development environment is installed:

```bash
make install TARGET=all
```

---

## Option 1: Creating a New Transport

Transports implement `contract.ITransportExtension` and
`contract.ITransportRuntime`. They control how bytes move over the wire
(obfuscation, authentication, framing, or custom protocols) and provide
target-side connector templates.

### 1. Scaffold the Package

To create an external drop-in transport (outside the repository tree):

```bash
make new-transport NAME=my_wire OUT_DIR=~/custom_transports
```

Or, to propose a built-in workspace transport inside this repository:

```bash
make new-transport NAME=my_wire
```

This creates a complete autonomous package:

```text
my_wire/
├── pyproject.toml
├── README.md
├── src/declusor_transport_my_wire/
│   ├── __init__.py
│   ├── transport.py
│   └── templates/
│       └── python_connector.py.tmpl
└── tests/
    ├── __init__.py
    └── test_conformance.py
```

### 2. Implement Wire Behavior

1. Add any CLI options in `configure_parser()` / `extract_options()` and validate
   them in `validate()` inside `transport.py`.
2. Wrap the physical socket stream in `wrap_transport()` (for example, using
   `contract.ITransportLayer` or a custom `contract.ITransport` decorator).
3. Update `templates/python_connector.py.tmpl` (and optionally add
   `posix_sh_connector.sh.tmpl`) so the target-side `_connect(sock=None)` matches
   your server-side framing.

### 3. Verify Conformance & Quality

For a workspace transport under `plugins/transports/my_wire`:

```bash
make install TARGET=transports TRANSPORT=my_wire
make check TARGET=transports TRANSPORT=my_wire
```

For an external drop-in transport under `~/custom_transports/my_wire`:

```bash
PYTHONPATH=src:~/custom_transports/my_wire/src .venv/bin/pytest ~/custom_transports/my_wire/tests -v
```

### 4. Test Live with the CLI

```bash
.venv/bin/declusor 127.0.0.1 4444 -i py_socket --transport-dir ~/custom_transports -T my_wire
```

---

## Option 2: Creating a New Implant

Implants implement `contract.IImplantExtension`, `contract.IImplantRuntime`,
`contract.IConnection`, and `contract.IOperationRenderer`. They define the
target-side agent runtime, launcher templates, standard libraries, and modules.

### 1. Scaffold the Package

For an external drop-in implant:

```bash
make new-implant NAME=my_agent OUT_DIR=~/custom_implants
```

Or, for a built-in workspace implant:

```bash
make new-implant NAME=my_agent
```

This creates:

```text
my_agent/
├── pyproject.toml
├── README.md
├── PROTOCOL.md
├── src/declusor_my_agent/
│   ├── __init__.py
│   ├── implant.py
│   ├── connection.py
│   └── renderer.py
├── assets/
│   ├── launchers/
│   │   ├── my_agent_client.py
│   │   └── my_agent_stager.py
│   ├── libraries/
│   └── modules/
└── tests/
    ├── __init__.py
    └── test_conformance.py
```

### 2. Implement Agent Logic

1. Declare `target_runtime`, `routes`, and `supported_launcher_kinds` in
   `implant.py`.
2. Implement wire framing and handshake verification in `connection.py` and
   opcode rendering in `renderer.py`.
3. Update the target-side client and stager scripts under `assets/launchers/`
   and document the wire protocol in `PROTOCOL.md`.

### 3. Verify Conformance & Quality

For a workspace implant under `plugins/implants/my_agent`:

```bash
make install TARGET=implants IMPLANT=my_agent
make check TARGET=implants IMPLANT=my_agent
make check TARGET=implant-assets IMPLANT=my_agent
```

For an external drop-in implant under `~/custom_implants/my_agent`:

```bash
PYTHONPATH=src:~/custom_implants/my_agent/src .venv/bin/pytest ~/custom_implants/my_agent/tests -v
```

### 4. Test Live with the CLI

```bash
.venv/bin/declusor 127.0.0.1 4444 --implant-dir ~/custom_implants -i my_agent -T tcp
```

---

## Before Opening a Pull Request

If you are contributing a new built-in plugin to this repository:

- Ensure `make check TARGET=all` passes with zero warnings or errors.
- Review [Compatibility](compatibility.md) and [Transport Layers](transport-layer.md)
  to confirm your plugin integrates cleanly with M × N composition.
- Follow the [Contributing Guide](../CONTRIBUTING.md) for commit messages and
  PR checklist requirements.
