# Transport Primitives Package

The **transport** package provides reusable low-level physical TCP transport primitives (`SocketTransport` and `TcpListener`) consumed by autonomous transport extensions under `plugins/transports/` and external third-party transport packages.

> [!NOTE]
> Depends only on `config`, `util`, and `contract`. Core layers (`core`, `app`, `main`, `controller`, `command`) never import this package directly.

## Modules

| Module             | Responsibility                                                                    |
| ------------------ | --------------------------------------------------------------------------------- |
| `socket_transport` | Low-level TCP socket byte-stream channel implementing `contract.ITransport`       |
| `tcp_listener`     | TCP server socket listener implementing `contract.ITransportListener`             |

## Design Principles

1. **Reusable Primitives Only**: concrete wire protocols (`tcp`, `xor`, `hmac`, etc.) live in autonomous packages under `plugins/transports/` registered via `declusor.transports`.
2. **Deterministic Exception Mapping**: OS socket timeouts and closures translate cleanly into `ConnectionTimeoutError`, `ConnectionClosed`, and `ConnectionError`.
3. **Idempotent Teardown**: closing transports and listeners is safe to repeat across error and normal exit paths.
