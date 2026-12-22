# Declusor HMAC Transport

Mutual HMAC-SHA256 authenticated and framed transport extension (`hmac`) over TCP for Python target runtimes.

## Capabilities

- Mutual 4-step challenge-response authentication handshake (`DECLHMAC1`) using constant-time MAC verification (`hmac.compare_digest`).
- Length-delimited, HMAC-SHA256 authenticated frame envelopes (`DHMACFR1`) with independent monotonic 64-bit counters in each direction to prevent tampering, reordering, and replay.
- Supports both `STAGED` socket-upgrade mode and `STAGELESS` mode for `python` implants.

## CLI Options

| Flag              | Description                                                                   |
| ----------------- | ----------------------------------------------------------------------------- |
| `--transport-key` | Optional non-empty pre-shared secret key (UTF-8 encoded). Falls back to `config.DEFAULT_HMAC_KEY` when omitted. |

> [!WARNING]
> Always supply a strong, unique `--transport-key`. This transport provides **authentication and integrity only** — payloads are transmitted in plaintext and are readable by passive observers.

## Connector Contract

`src/declusor_transport_hmac/templates/python_connector.py.tmpl` implements the `initiator` side of the handshake inside `_connect(sock=None)`, while `HmacTransportRuntime` defaults to `role="responder"` on the listener.

## Wire Protocol

1. **Handshake (`DECLHMAC1`)**: 4 messages (`I`, `R`, `P`, `A`) exchanging 32-byte nonces and domain-separated HMAC-SHA256 tags (`response`, `proof`, `ack`).
2. **Data Frames (`DHMACFR1`)**: Each outbound write is chunked and sent as `[magic:8s="DHMACFR1"][counter:uint64][length:uint32][payload][tag:32B]`, where `tag = HMAC-SHA256(key, direction_label, header, payload)`.
3. **Bounds & Lifecycle**: Enforces `config.MAX_TLV_FRAME_SIZE`, rejects counter overflow, verifies clean EOF on frame boundaries, and clears internal buffers on `close()`.

## Package Layout

| Path                                             | Responsibility                                        |
| ------------------------------------------------ | ----------------------------------------------------- |
| `src/declusor_transport_hmac/transport.py`       | `HmacTransportExtension` and `HmacTransportRuntime`   |
| `src/declusor_transport_hmac/layer.py`           | `HmacTransport` (`ITransportLayer` decorator)         |
| `src/declusor_transport_hmac/templates/`         | Embedded Python initiator connector template          |
| `tests/`                                         | Security, framing, conformance, and round-trip tests  |

## Development and Validation

```bash
make check TARGET=transports TRANSPORT=hmac
```
