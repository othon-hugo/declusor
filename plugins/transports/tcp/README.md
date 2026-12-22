# Declusor TCP Transport

Plain bidirectional TCP byte-stream transport extension (`tcp`) supporting both `python` and `posix_sh` target runtimes.

## Capabilities

- Direct unencrypted TCP byte stream (default transport when `-T` is omitted).
- Supports both `python` and `posix_sh` implants, including `STAGED` socket-upgrade mode and `STAGELESS` mode.
- Uses `declusor.transport.TcpListener` and `SocketTransport` on the operator host with zero external dependencies.

## CLI Options

This transport accepts no transport-specific CLI flags. It binds on the positional `<host>` and `<port>` passed to `declusor`.

## Connector Contract

Target-side connector templates live under `src/declusor_transport_tcp/templates/`:

- `python_connector.py.tmpl`: exposes `_connect(sock=None)` returning a channel supporting `write`, `read_exact`, and `close`.
- `posix_sh_connector.sh.tmpl`: opens `/dev/tcp/<host>/<port>` on file descriptor 3 (or reuses an inherited FD 3 in staged mode).

## Wire Protocol

Raw TCP stream with zero framing headers, obfuscation, or authentication. Do not use over untrusted networks when confidentiality or integrity is required.

## Package Layout

| Path                                             | Responsibility                                   |
| ------------------------------------------------ | ------------------------------------------------ |
| `src/declusor_transport_tcp/transport.py`        | `TcpTransportExtension` and `TcpTransportRuntime` |
| `src/declusor_transport_tcp/templates/`          | Embedded Python and POSIX shell connector templates |
| `tests/`                                         | Conformance and connector round-trip tests       |

## Development and Validation

```bash
make check TARGET=transports TRANSPORT=tcp
```
