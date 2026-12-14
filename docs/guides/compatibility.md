# Implant & Transport Compatibility

Declusor separates **what runs on the target** (**Implants**) from **how data travels over the wire** (**Transports**). Because both sides are independently extensible, Declusor automatically checks whether a chosen pair can work together before opening any network listener.

## How Compatibility Works

When you launch a session (for example `declusor 127.0.0.1 4444 -i py_socket -T hmac`), Declusor compares the requirements of the selected **Implant** against the capabilities of the selected **Transport**:

```mermaid
flowchart LR
    Implant["Implant\n(Target Runtime, Delivery Mode,\nStream Requirements)"] --> Gate{"Compatibility Check"}
    Transport["Transport\n(Available Target Connectors,\nStream Capabilities)"] --> Gate
    Gate -- "Compatible" --> Start["Start Listener & Session"]
    Gate -- "Incompatible" --> Suggest["Fail Fast with Reasons &\nCompatible Alternatives"]
```

Four questions are verified automatically before the session starts:

1. **Target Runtime**: Does the transport provide a target-side connector for the environment where the implant runs (for example Python vs POSIX shell)?
2. **Transport Allowlist**: If the implant restricts which transports it accepts, is the chosen transport allowed?
3. **Stream Safety**: If the implant sends raw binary frames, does the transport guarantee a binary-safe channel?
4. **Delivery Mode**: Does the implant support the selected delivery mode (`staged` or `stageless`), and can the transport upgrade an already-open connection when running in `staged` mode?

## Built-in Compatibility Matrix

| Implant        | Target Environment | `tcp` | `xor` | `hmac` |
| :------------- | :----------------- | :---: | :---: | :----: |
| `shell_socket` | POSIX Shell        |  Yes  |  No   |   No   |
| `py_socket`    | Python             |  Yes  |  Yes  |  Yes   |

- **`shell_socket`** operates over a POSIX shell environment and currently pairs with **`tcp`**.
- **`py_socket`** operates in a Python runtime and pairs with **`tcp`**, **`xor`**, and **`hmac`**.

## Actionable Error Feedback

If you combine an incompatible pair — such as `-i shell_socket -T hmac` — Declusor refuses to start the listener and immediately reports:

- **Why** the combination cannot work together;
- **Which transports** are compatible with the implant you selected;
- **Which implants** are compatible with the transport you selected.

This prevents silent hangs, broken launchers, or mismatched wire handshakes during an operation.

## Extending Compatibility

Compatibility is driven directly by the connectors packaged with each transport:

- Adding a new target connector template to a transport automatically makes that transport compatible with implants targeting that environment — no core framework changes are required.
- Custom implants and transports loaded from drop-in directories (`--implant-dir`, `--transport-dir`) or installed packages participate in the exact same compatibility check and suggestion flow.
