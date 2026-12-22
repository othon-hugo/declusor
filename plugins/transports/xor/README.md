# Declusor XOR Transport

Symmetric repeating-key XOR stream obfuscation transport extension (`xor`) over TCP for Python target runtimes.

## Capabilities

- Repeating-key byte-by-byte XOR stream transformation over TCP.
- Tracks egress (`_write_offset`) and ingress (`_read_offset`) cursors independently, making the stream immune to arbitrary TCP fragmentation.
- Supports both `STAGED` socket-upgrade mode and `STAGELESS` mode for `python` implants.

## CLI Options

| Flag              | Description                                                                   |
| ----------------- | ----------------------------------------------------------------------------- |
| `--transport-key` | Optional non-empty repeating key string (UTF-8 encoded). Falls back to `config.DEFAULT_XOR_KEY` when omitted. |

> [!WARNING]
> Always pass an explicit `--transport-key` in real assessments. Repeating-key XOR provides **obfuscation only** — it does not offer cryptographic confidentiality or integrity against known-plaintext analysis.

## Connector Contract

`src/declusor_transport_xor/templates/python_connector.py.tmpl` defines `_connect(sock=None)` returning a stream wrapper matching `XorTransport`'s independent read/write offsets.

## Wire Protocol

Each byte at egress cursor `i` is transformed as `b ^ key[i % len(key)]` with zero frame headers or trailers. Ingress applies the identical operation using its own independent cursor.

## Package Layout

| Path                                             | Responsibility                                        |
| ------------------------------------------------ | ----------------------------------------------------- |
| `src/declusor_transport_xor/transport.py`        | `XorTransportExtension` and `XorTransportRuntime`     |
| `src/declusor_transport_xor/layer.py`            | `XorTransport` (`ITransportLayer` decorator)          |
| `src/declusor_transport_xor/templates/`          | Embedded Python connector template                    |
| `tests/`                                         | Unit, conformance, and connector round-trip tests     |

## Development and Validation

```bash
make check TARGET=transports TRANSPORT=xor
```
