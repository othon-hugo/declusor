"""Authenticated transport layer using HMAC-SHA256 frame envelopes and session KDF."""

import hashlib
import secrets
import struct
import threading
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal, NoReturn

from declusor import config, contract, util

HmacRole = Literal["initiator", "responder"]

_MAX_FRAME_COUNTER: Final[int] = (1 << 64) - 1
_DEFAULT_HANDSHAKE_TIMEOUT_SECONDS: Final[float] = 10.0


class HmacTransport(contract.ITransportLayer):
    """Authenticate and integrity-protect a byte stream with a shared secret.

    This layer does not encrypt payloads. It performs a mutual HMAC handshake in
    ``establish()``, derives distinct per-session directional keys bound to the
    handshake magic and nonces, and wraps outbound writes in length-delimited
    frames with a 36-byte authenticated header and 32-byte payload MAC.
    """

    _HANDSHAKE_MAGIC: Final[bytes] = b"DECLHMAC1"
    _HANDSHAKE_NONCE_SIZE: Final[int] = 32
    _HANDSHAKE_PREFIX_SIZE: Final[int] = len(_HANDSHAKE_MAGIC) + 1
    _MSG_INITIATOR: Final[bytes] = b"I"
    _MSG_RESPONDER: Final[bytes] = b"R"
    _MSG_PROOF: Final[bytes] = b"P"
    _MSG_ACK: Final[bytes] = b"A"
    _LABEL_RESPONSE: Final[bytes] = b"response"
    _LABEL_PROOF: Final[bytes] = b"proof"
    _LABEL_ACK: Final[bytes] = b"ack"
    _LABEL_KDF_I2R: Final[bytes] = b"declusor-hmac-kdf-i2r"
    _LABEL_KDF_R2I: Final[bytes] = b"declusor-hmac-kdf-r2i"
    _LABEL_FRAME_HEADER: Final[bytes] = b"hdr"
    _LABEL_FRAME_BODY: Final[bytes] = b"frm"
    _TAG_SIZE: Final[int] = hashlib.sha256().digest_size
    _HEADER_TAG_SIZE: Final[int] = 16
    _FRAME_PREFIX: Final[struct.Struct] = struct.Struct(">8sQI")
    _FRAME_HEADER_SIZE: Final[int] = _FRAME_PREFIX.size + _HEADER_TAG_SIZE
    _FRAME_MAGIC: Final[bytes] = b"DHMACFR1"
    _MAX_FRAME_PAYLOAD_SIZE: Final[int] = config.DEFAULT_TRANSPORT_FRAME_SIZE

    def __init__(
        self,
        transport: contract.ITransport,
        key: bytes,
        *,
        role: HmacRole,
        handshake_timeout: float = _DEFAULT_HANDSHAKE_TIMEOUT_SECONDS,
    ) -> None:
        """Initialize an HMAC transport with a non-empty pre-shared key."""

        super().__init__(transport)

        self._key = util.validate_non_empty_key(key, label="HMAC key")

        if role not in ("initiator", "responder"):
            raise ValueError(f"Unsupported HMAC role: {role!r}.")

        self._handshake_timeout = util.validate_timeout(
            handshake_timeout,
            allow_zero=False,
            label="HMAC handshake timeout",
        )
        self._role = role
        self._closed = False
        self._established = False
        self._send_key = b""
        self._receive_key = b""
        self._send_counter = 0
        self._receive_counter = 0
        self._pending_payload = bytearray()
        self._state_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._establish_lock = threading.Lock()

    def __repr__(self) -> str:
        """Return a safe representation with the pre-shared key redacted."""

        with self._state_lock:
            established = self._established

        return f"{type(self).__name__}(role={self._role!r}, key=<redacted>, established={established})"

    @property
    def is_closed(self) -> bool:
        """Return True if this layer or the underlying transport is closed."""

        with self._state_lock:
            if self._closed:
                return True

        return super().is_closed

    @property
    def is_established(self) -> bool:
        """Return whether the mutual HMAC handshake has completed."""

        with self._state_lock:
            return self._established

    @property
    def metadata(self) -> Mapping[str, str]:
        """Return read-only transport metadata including the HMAC-SHA256 identifier."""

        return MappingProxyType({**super().metadata, "Transport": "hmac-sha256"})

    def establish(self) -> None:
        """Perform underlying establishment and mutual HMAC authentication."""

        with self._establish_lock:
            with self._state_lock:
                if self._closed or self._transport.is_closed:
                    raise config.ConnectionClosed("Cannot establish a closed HMAC transport.")

                if self._established:
                    return

            prior_timeout = self._transport.timeout
            applied_handshake_timeout = prior_timeout is None

            try:
                super().establish()

                if applied_handshake_timeout:
                    self._transport.timeout = self._handshake_timeout

                if self._role == "initiator":
                    transcript = self._establish_initiator()
                else:
                    transcript = self._establish_responder()
            except (config.ConnectionClosed, config.ConnectionTimeoutError, config.ConnectionError):
                self.close()
                raise
            except (ValueError, struct.error) as error:
                self.close()
                raise config.ConnectionError(f"Invalid HMAC handshake: {error}") from error
            finally:
                if applied_handshake_timeout and not self.is_closed:
                    self._transport.timeout = None

            i2r_key = util.compute_hmac_sha256(self._key, self._LABEL_KDF_I2R, transcript)
            r2i_key = util.compute_hmac_sha256(self._key, self._LABEL_KDF_R2I, transcript)

            with self._state_lock:
                if self._closed or self._transport.is_closed:
                    raise config.ConnectionClosed("Cannot establish a closed HMAC transport.")

                self._send_key = i2r_key if self._role == "initiator" else r2i_key
                self._receive_key = r2i_key if self._role == "initiator" else i2r_key
                self._established = True

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read and authenticate payload bytes, returning ``b""`` on clean EOF at a frame boundary."""

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        with self._read_lock:
            with self._state_lock:
                if self._closed or self._transport.is_closed:
                    raise config.ConnectionClosed("Cannot read from a closed HMAC transport.")

                if not self._established:
                    raise config.ConnectionError("HMAC transport has not been established.")

                if self._pending_payload:
                    return self._take_pending(max_bytes)

                receive_key = self._receive_key
                expected_counter = self._receive_counter

            header = self._read_frame_header()

            if header is None:
                with self._state_lock:
                    if self._closed:
                        raise config.ConnectionClosed("Cannot read from a closed HMAC transport.")

                return b""

            header_prefix = header[: self._FRAME_PREFIX.size]
            received_header_tag = header[self._FRAME_PREFIX.size :]

            if not util.constant_time_equals(received_header_tag, self._header_tag(receive_key, header_prefix)):
                self._fail_protocol("HMAC frame header authentication failed.")

            magic, counter, length = self._FRAME_PREFIX.unpack(header_prefix)

            if magic != self._FRAME_MAGIC:
                self._fail_protocol("Invalid HMAC frame magic.")

            if counter != expected_counter:
                self._fail_protocol(f"Unexpected HMAC frame counter {counter}; expected {expected_counter}.")

            if length == 0:
                self._fail_protocol("HMAC frame payload cannot be empty.")

            if length > self._MAX_FRAME_PAYLOAD_SIZE:
                self._fail_protocol(f"HMAC frame payload size {length} exceeds maximum {self._MAX_FRAME_PAYLOAD_SIZE}.")

            try:
                payload = self._transport.read_exact(length)
                received_tag = self._transport.read_exact(self._TAG_SIZE)
            except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
                self.close()
                raise

            expected_tag = self._frame_tag(receive_key, header, payload)

            if not util.constant_time_equals(received_tag, expected_tag):
                self._fail_protocol("HMAC frame authentication failed.")

            with self._state_lock:
                if self._closed or not self._established:
                    raise config.ConnectionClosed("Cannot read from a closed HMAC transport.")

                self._receive_counter += 1
                self._pending_payload.extend(payload)

                return self._take_pending(max_bytes)

    def write(self, data: bytes, /) -> None:
        """Authenticate and send payload bytes, chunking across 64 KiB frames."""

        with self._write_lock:
            with self._state_lock:
                if self._closed or self._transport.is_closed:
                    raise config.ConnectionClosed("Cannot write to a closed HMAC transport.")

                if not self._established:
                    raise config.ConnectionError("HMAC transport has not been established.")

                if not data:
                    return

                send_key = self._send_key

            for offset in range(0, len(data), self._MAX_FRAME_PAYLOAD_SIZE):
                with self._state_lock:
                    if self._closed or not self._established:
                        raise config.ConnectionClosed("Cannot write to a closed HMAC transport.")

                    if self._send_counter > _MAX_FRAME_COUNTER:
                        exhausted = True
                    else:
                        exhausted = False
                        counter = self._send_counter

                if exhausted:
                    self._fail_protocol("HMAC outbound frame counter exhausted.")

                chunk = data[offset : offset + self._MAX_FRAME_PAYLOAD_SIZE]
                header_prefix = self._FRAME_PREFIX.pack(self._FRAME_MAGIC, counter, len(chunk))
                header = header_prefix + self._header_tag(send_key, header_prefix)
                frame_tag = self._frame_tag(send_key, header, chunk)

                try:
                    self._transport.write(header + chunk + frame_tag)
                except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
                    self.close()
                    raise

                with self._state_lock:
                    if not self._closed:
                        self._send_counter += 1

    def close(self) -> None:
        """Clear keys and pending plaintext buffer, reset establishment state, and close the underlying transport."""

        with self._state_lock:
            self._closed = True
            self._established = False
            self._send_key = b""
            self._receive_key = b""
            self._pending_payload.clear()

        super().close()

    def _read_frame_header(self) -> bytes | None:
        """Read a complete 36-byte frame header, returning ``None`` on clean EOF before any header byte."""

        header_size = self._FRAME_HEADER_SIZE

        try:
            first_chunk = self._transport.read(header_size)
        except config.ConnectionTimeoutError:
            raise
        except (config.ConnectionClosed, config.ConnectionError):
            self.close()
            raise

        if not first_chunk:
            return None

        if len(first_chunk) == header_size:
            return first_chunk

        try:
            remaining = self._transport.read_exact(header_size - len(first_chunk))
        except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
            self.close()
            raise

        return first_chunk + remaining

    def _establish_initiator(self) -> bytes:
        """Execute the client-side mutual HMAC handshake and return the bound transcript."""

        initiator_nonce = secrets.token_bytes(self._HANDSHAKE_NONCE_SIZE)
        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_INITIATOR + initiator_nonce)

        response = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE + self._TAG_SIZE)

        if response[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_RESPONDER:
            raise config.ConnectionError("Invalid HMAC responder handshake.")

        responder_nonce = response[self._HANDSHAKE_PREFIX_SIZE : self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE]
        received_tag = response[self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE :]
        transcript = self._HANDSHAKE_MAGIC + initiator_nonce + responder_nonce

        if not util.constant_time_equals(received_tag, self._tag(self._LABEL_RESPONSE, transcript)):
            raise config.ConnectionError("HMAC responder authentication failed.")

        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_PROOF + self._tag(self._LABEL_PROOF, transcript))
        confirmation = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._TAG_SIZE)

        if confirmation[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_ACK:
            raise config.ConnectionError("Invalid HMAC server confirmation.")

        if not util.constant_time_equals(confirmation[self._HANDSHAKE_PREFIX_SIZE :], self._tag(self._LABEL_ACK, transcript)):
            raise config.ConnectionError("Invalid HMAC server confirmation.")

        return transcript

    def _establish_responder(self) -> bytes:
        """Execute the server-side mutual HMAC handshake and return the bound transcript."""

        hello = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE)

        if hello[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_INITIATOR:
            raise config.ConnectionError("Invalid HMAC initiator handshake.")

        initiator_nonce = hello[self._HANDSHAKE_PREFIX_SIZE :]
        responder_nonce = secrets.token_bytes(self._HANDSHAKE_NONCE_SIZE)
        transcript = self._HANDSHAKE_MAGIC + initiator_nonce + responder_nonce

        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_RESPONDER + responder_nonce + self._tag(self._LABEL_RESPONSE, transcript))

        proof = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._TAG_SIZE)

        if proof[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_PROOF:
            raise config.ConnectionError("HMAC initiator authentication failed.")

        if not util.constant_time_equals(proof[self._HANDSHAKE_PREFIX_SIZE :], self._tag(self._LABEL_PROOF, transcript)):
            raise config.ConnectionError("HMAC initiator authentication failed.")

        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_ACK + self._tag(self._LABEL_ACK, transcript))

        return transcript

    def _tag(self, label: bytes, *parts: bytes) -> bytes:
        """Compute a handshake HMAC-SHA256 digest under the pre-shared key."""

        return util.compute_hmac_sha256(self._key, label, *parts)

    def _header_tag(self, key: bytes, header_prefix: bytes) -> bytes:
        """Compute the truncated 16-byte authentication tag over the 20-byte frame prefix."""

        return util.compute_hmac_sha256(key, self._LABEL_FRAME_HEADER, header_prefix)[: self._HEADER_TAG_SIZE]

    def _frame_tag(self, key: bytes, header: bytes, payload: bytes) -> bytes:
        """Compute the 32-byte authentication tag over the authenticated header and payload."""

        return util.compute_hmac_sha256(key, self._LABEL_FRAME_BODY, header, payload)

    def _take_pending(self, max_bytes: int) -> bytes:
        """Pop up to ``max_bytes`` of verified plaintext from the internal pending buffer."""

        chunk = bytes(self._pending_payload[:max_bytes])
        del self._pending_payload[: len(chunk)]

        return chunk

    def _fail_protocol(self, message: str) -> NoReturn:
        """Close the transport and abort with a protocol-level ``ConnectionError``."""

        self.close()
        raise config.ConnectionError(message)
