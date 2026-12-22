# Implant Assets

**Implant Assets** are target-side scripts, bootstrap stagers, runtime libraries, and operational modules bundled with each Declusor client implant.

## The Problem It Solves

Traditional reverse shells treat remote targets as blunt interactive terminals, requiring operators to manually paste snippets, copy files individually, or deal with missing tools and differing runtime versions across target systems:

- **Lack of Portability**: Commands often assume specific binaries (like `curl`, `wget`, or `python3`) are installed, failing abruptly when a target uses minimal base images or restricted shells.
- **Operator Noise & Leakage**: Unchecked command failures and syntax errors spray stderr back into operator terminals and system log files on the target.
- **Monolithic Inflexibility**: Packing all capabilities into the initial reverse shell makes payloads huge, noisy, and difficult to deliver through size-constrained vectors.

Declusor solves this by organizing target-side payloads into a structured asset hierarchy (`launchers/`, `libraries/`, and `modules/`) managed by each implant's `IImplantProcessor` (typically `core.AssetProcessor`) and `contract.ImplantFilesystem`.

## Asset Directory Layout

Each implant declares an `assets/` directory adhering to the standard structure:

```mermaid
flowchart TD
    ImplantAssets["Implant Assets Root\n(plugins/implants/<implant_name>/assets/)"]

    Launchers["launchers/\nInitial Bootstrap Payloads"]
    Libraries["libraries/\nAnti-Corruption Layer (ACL) & Standard Library"]
    Modules["modules/\nOn-Demand Capabilities by Category"]

    ImplantAssets --> Launchers
    ImplantAssets --> Libraries
    ImplantAssets --> Modules

    Launchers --> Stager["*_stager.* (Micro-Stager)"]
    Launchers --> Client["*_client.* (Full Framed Client)"]

    Libraries --> Default["default.sh / default.py"]

    Modules --> Discovery["discovery/"]
    Modules --> Collection["collection/"]
    Modules --> CredAccess["cred_access/"]
    Modules --> Persistence["persistence/"]
    Modules --> Privesc["privesc/"]
    Modules --> Evasion["evasion/"]
    Modules --> Lateral["lateral/"]
```

| Asset Tier    | Directory    | Execution Timing                     | Purpose & Responsibilities                                                                                                     |
| :------------ | :----------- | :----------------------------------- | :----------------------------------------------------------------------------------------------------------------------------- |
| **Launchers** | `launchers/` | Initial connection bootstrap         | Stage 0 micro-stagers (`*_stager.*`) and standalone framed clients (`*_client.*`) delivered via `--launcher-kind`.             |
| **Libraries** | `libraries/` | Client initialization                | Target standard library (`default.sh`, `default.py`) loaded once at session startup, acting as an Anti-Corruption Layer (ACL). |
| **Modules**   | `modules/`   | On-demand (`load <category/module>`) | Domain-specific reconnaissance and task scripts executed in memory via the session runner.                                     |

## Asset Components & Architecture

### 1. Launchers (`launchers/`)

Launchers are the entry points to establishing a Declusor session on the target:

- **Stagers (`*_stager.*`)**: Ultra-compact bootstrap loaders (~85-95 bytes in Bash 3.2+, ~330-345 bytes in Python 3.6+). When executed on the target, the stager connects back over TCP, downloads the full client script from Declusor over the exact same socket, and executes it in memory without spawning secondary network connections.
- **Clients (`*_client.*`)**: Complete protocol clients implementing framing (such as `chunked_tlv` in `py_socket` or `ephemeral_envelope` in `shell_socket`), heartbeat handling, and command evaluation. In staged delivery, the client is streamed automatically by Declusor upon connection; in stageless delivery, it is directly embedded in the initial launcher.

### 2. Libraries (`libraries/`)

The standard library serves as an in-memory **Anti-Corruption Layer (ACL)** on the target machine. Instead of relying on a single hardcoded system binary, library functions abstract common operations across multi-tool fallback chains:

```mermaid
flowchart LR
    Module["Asset Module\n(e.g., discovery/system)"] --> ACL["Library Function\n(e.g., encode_b64)"]

    ACL --> Try1{"Try Native / Built-in"}
    Try1 -- "Available" --> Done["Execute Silently"]
    Try1 -- "Missing" --> Try2{"Try System Tools\n(openssl, perl, python, xxd)"}
    Try2 -- "Success" --> Done
    Try2 -- "All Failed" --> Suppress["Silent Fallback\n(Suppress Error & Return Empty)"]
```

Key ACL abstractions implemented across `libraries/` files:

- **Encoding & Hashing**: `encode_b64`, `decode_b64`, `hash_value`.
- **File Storage & Transfer**: `store_file`, `read_file` (bounded 64 MiB Base64 envelope `OK:<b64>` / `ERR:<reason>`), `remove_file`.
- **Compression & Archiving**: `compress_gzip`, `decompress_gzip`, `archive_dir`, `extract_archive`.
- **HTTP / Remote Retrieval**: `fetch_url`.
- **Process & Socket Inspection**: `list_processes`, `list_sockets`.
- **Silent Error Suppression**: All library primitives route `stderr` to `/dev/null` so that internal probing failures never pollute the operator's terminal or generate telemetry noise on the target.

### 3. Modules (`modules/`)

Modules are domain-specific scripts organized into capability directories (`discovery/`, `collection/`, `cred_access/`, `persistence/`, `privesc/`, `evasion/`, `lateral/`). Not every implant ships every category by default; missing directories represent planned extension categories.

- **Header Standardization**: Every module should begin with a standardized, generic capability header (avoiding rigid tool-specific naming):
  ```bash
  # ---
  # Module: System Environment & Runtime Reconnaissance
  # Description: Gathers hardware, kernel, distribution, and container indicators.
  # ---
  ```
- **Library Integration**: Modules invoke `libraries/` primitives rather than raw shell pipelines. For example, modules use `label "Section"` and `format_perms` to render structured output consistently across targets.
- **On-Demand Loading**: In interactive sessions, operators load modules using the built-in `load` command:
  ```bash
  [declusor] load discovery/system
  [declusor] load collection/ssh
  ```

## Discovery and Path Resolution

Declusor resolves implant assets at runtime through `declusor.contract.ImplantFilesystem`:

```python
implant_fs = ImplantFilesystem.from_root(implant_dir)

# Access typed asset subdirectories
launchers_dir = implant_fs.launchers  # -> assets/launchers
libraries_dir = implant_fs.libraries  # -> assets/libraries
modules_dir = implant_fs.modules  # -> assets/modules
```

When running in CLI mode, the interactive REPL automatically binds tab completion to the active implant's `assets/modules/` directory:

- Typing `load <TAB>` presents the available categories and module scripts.
- The path resolver automatically suppresses internal development artifacts (`__pycache__`, `.git`, `.venv`, `.pyc`).

## Customizing Assets (`--assets-dir`)

Operators can override the active implant's built-in asset directory using the `--assets-dir` CLI option:

```bash
# Start listener with a custom assets tree
declusor 127.0.0.1 4444 -i shell_socket --assets-dir /opt/custom-assets
```

When `--assets-dir` is provided, Declusor replaces the implant's default asset root, allowing operators to deploy tailored standard libraries or proprietary module sets without modifying the core repository.

## Asset Verification and Quality Control

All implant assets undergo automated linting and syntax validation as part of the project test lifecycle:

```bash
# Validate scripts across all implant assets
make check TARGET=implant-assets

# Check implant formatting, linting, types, and tests
make check TARGET=implants
```

- **Shell Assets (`shell_socket`)**: Validated against `shellcheck` with project-level `.shellcheckrc` configuration enforcing portable syntax and POSIX safety.
- **Python Assets (`py_socket`)**: Validated via `py_compile` in `make check TARGET=implant-assets` and linted for Python 3.6+ target compatibility using `plugins/implants/py_socket/assets/ruff.toml`.
