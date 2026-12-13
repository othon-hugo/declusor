# Transport Package

The **transport** package provides concrete implementations of the transport abstractions defined in `declusor.contract.transport`. It encapsulates physical network byte-stream I/O (TCP sockets, listeners) and composable stream obfuscation / encryption decorators, completely isolating low-level OS networking mechanics from session-layer protocols.

> [!NOTE]
> This package depends only on `config`, `contract`, and `util`. It has zero dependencies on `core`, `command`, `controller`, `presentation`, `main`, or external `plugins`.

## Modules

| Module             | Responsibility                                                                                    |
| :----------------- | :------------------------------------------------------------------------------------------------ |
| `tcp_listener`     | TCP server listener (`TcpListener`) binding network addresses and accepting transports            |
| `socket_transport` | Connected TCP socket transport (`SocketTransport`) with fail-fast exception mapping               |
| `hmac_transport`   | Authenticated frame transport decorator (`HmacTransport`) using HMAC-SHA256                       |
| `xor_transport`    | Repeating-key stream cipher decorator (`XorTransport`) resilient to TCP fragmentation             |
| `factory`          | Single-layer transport wrapper factory (`wrap_transport`) supporting `tcp`, `xor`, and `hmac`     |

## Design Principles

1. **Clean Exception Translation**: low-level OS networking errors (`BrokenPipeError`, `ConnectionResetError`, `TimeoutError`, `socket.error`) are deterministically caught and translated into domain exceptions (`ConnectionClosed`, `ConnectionTimeoutError`, `ConnectionError`).
2. **Selectable Transport Layers**: the `ITransportLayer` abstract base provides delegation of lifecycle properties and resource management, so decorators like `XorTransport` and `HmacTransport` only implement their transport-specific I/O and handshake logic. Callers select a single transport method (`tcp`, `xor`, or `hmac`) via `wrap_transport()`.
3. **Stream Segmentation Immunity**: stream ciphers track independent egress (`_write_offset`) and ingress (`_read_offset`) cursors, ensuring that arbitrary TCP packet fragmentation never corrupts or desynchronizes communications.
4. **Idempotent Resource Management**: all transports and listeners provide idempotent `close()` methods and full context manager (`with`) support.
