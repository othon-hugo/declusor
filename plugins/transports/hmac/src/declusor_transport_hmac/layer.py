"""Authenticated transport layer using HMAC-SHA256 frame envelopes."""

import hashlib
import secrets
import struct
from typing import Final, Literal, NoReturn

from declusor import config, contract, util

HmacRole = Literal["initiator", "responder"]

_MAX_FRAME_COUNTER: Final[int] = (1 << 64) - 1


class HmacTransport(contract.ITransportLayer):
    """Authenticate and integrity-protect a byte stream with a shared secret.

    This layer does not encrypt payloads. It performs a mutual HMAC handshake in
    ``establish()`` and then wraps outbound writes in length-delimited
    authenticated frames with an independent monotonic counter in each direction.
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
    _LABEL_INITIATOR_FRAME: Final[bytes] = b"initiator-frame"
    _LABEL_RESPONDER_FRAME: Final[bytes] = b"responder-frame"
    _TAG_SIZE: Final[int] = hashlib.sha256().digest_size
    _FRAME_HEADER: Final[struct.Struct] = struct.Struct(">8sQI")
    _FRAME_MAGIC: Final[bytes] = b"DHMACFR1"

    def __init__(self, transport: contract.ITransport, key: bytes, *, role: HmacRole) -> None:
        """Initialize an HMAC transport with a non-empty pre-shared key."""

        super().__init__(transport)

        self._key = util.validate_non_empty_key(key, label="HMAC key")

        if role not in ("initiator", "responder"):
            raise ValueError(f"Unsupported HMAC role: {role!r}.")

        self._role = role
        self._established = False
        self._send_counter = 0
        self._receive_counter = 0
        self._pending_payload = bytearray()

    def __repr__(self) -> str:
        """Return a safe representation with the pre-shared key redacted."""

        return f"{type(self).__name__}(role={self._role!r}, key=<redacted>, established={self._established})"

    @property
    def is_established(self) -> bool:
        """Return whether the mutual HMAC handshake has completed."""

        return self._established

    def establish(self) -> None:
        """Perform underlying establishment and mutual HMAC authentication."""

        if self.is_closed:
            raise config.ConnectionClosed("Cannot establish a closed HMAC transport.")

        if self._established:
            return

        try:
            super().establish()

            if self._role == "initiator":
                self._establish_initiator()
            else:
                self._establish_responder()
        except (config.ConnectionClosed, config.ConnectionTimeoutError, config.ConnectionError):
            self.close()
            raise
        except (ValueError, struct.error) as error:
            self.close()
            raise config.ConnectionError(f"Invalid HMAC handshake: {error}") from error

        self._established = True

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read and authenticate payload bytes, returning ``b""`` on clean EOF at a frame boundary."""

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        if self.is_closed:
            raise config.ConnectionClosed("Cannot read from a closed HMAC transport.")

        if not self._established:
            raise config.ConnectionError("HMAC transport has not been established.")

        if self._pending_payload:
            return self._take_pending(max_bytes)

        header = self._read_frame_header()

        if header is None:
            return b""

        magic, counter, length = self._FRAME_HEADER.unpack(header)

        if magic != self._FRAME_MAGIC:
            self._fail_protocol("Invalid HMAC frame magic.")

        if counter != self._receive_counter:
            self._fail_protocol(f"Unexpected HMAC frame counter {counter}; expected {self._receive_counter}.")

        if length == 0:
            self._fail_protocol("HMAC frame payload cannot be empty.")

        if length > config.MAX_TLV_FRAME_SIZE:
            self._fail_protocol(f"HMAC frame payload size {length} exceeds maximum {config.MAX_TLV_FRAME_SIZE}.")

        try:
            payload = self._transport.read_exact(length)
            received_tag = self._transport.read_exact(self._TAG_SIZE)
        except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
            self.close()
            raise

        expected_tag = self._tag(self._receive_label, header, payload)

        if not util.constant_time_equals(received_tag, expected_tag):
            self._fail_protocol("HMAC frame authentication failed.")

        self._receive_counter += 1
        self._pending_payload.extend(payload)
        return self._take_pending(max_bytes)

    def write(self, data: bytes, /) -> None:
        """Authenticate and send payload bytes, chunking across frames if larger than ``MAX_TLV_FRAME_SIZE``."""

        if self.is_closed:
            raise config.ConnectionClosed("Cannot write to a closed HMAC transport.")

        if not self._established:
            raise config.ConnectionError("HMAC transport has not been established.")

        if not data:
            return

        for offset in range(0, len(data), config.MAX_TLV_FRAME_SIZE):
            if self._send_counter > _MAX_FRAME_COUNTER:
                self._fail_protocol("HMAC outbound frame counter exhausted.")

            chunk = data[offset : offset + config.MAX_TLV_FRAME_SIZE]
            header = self._FRAME_HEADER.pack(self._FRAME_MAGIC, self._send_counter, len(chunk))
            try:
                self._transport.write(header + chunk + self._send_label_tag(header, chunk))
            except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
                self.close()
                raise
            self._send_counter += 1

    def close(self) -> None:
        """Clear pending plaintext buffer, reset establishment state, and close the underlying transport."""

        self._pending_payload.clear()
        self._established = False
        super().close()

    @property
    def _send_label(self) -> bytes:
        """Return the direction label for locally sent frames."""

        return self._LABEL_INITIATOR_FRAME if self._role == "initiator" else self._LABEL_RESPONDER_FRAME

    @property
    def _receive_label(self) -> bytes:
        """Return the direction label for remotely sent frames."""

        return self._LABEL_RESPONDER_FRAME if self._role == "initiator" else self._LABEL_INITIATOR_FRAME

    def _read_frame_header(self) -> bytes | None:
        """Read a complete frame header, returning ``None`` on clean EOF before any header byte."""

        header_size = self._FRAME_HEADER.size
        first_chunk = self._transport.read(header_size)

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

    def _establish_initiator(self) -> None:
        """Execute the client-side mutual HMAC handshake."""

        initiator_nonce = secrets.token_bytes(self._HANDSHAKE_NONCE_SIZE)
        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_INITIATOR + initiator_nonce)

        response = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE + self._TAG_SIZE)

        if response[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_RESPONDER:
            raise config.ConnectionError("Invalid HMAC responder handshake.")

        responder_nonce = response[self._HANDSHAKE_PREFIX_SIZE : self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE]
        received_tag = response[self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE :]
        transcript = initiator_nonce + responder_nonce

        if not util.constant_time_equals(received_tag, self._tag(self._LABEL_RESPONSE, transcript)):
            raise config.ConnectionError("HMAC responder authentication failed.")

        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_PROOF + self._tag(self._LABEL_PROOF, transcript))
        confirmation = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._TAG_SIZE)

        if confirmation[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_ACK:
            raise config.ConnectionError("Invalid HMAC server confirmation.")

        if not util.constant_time_equals(confirmation[self._HANDSHAKE_PREFIX_SIZE :], self._tag(self._LABEL_ACK, transcript)):
            raise config.ConnectionError("Invalid HMAC server confirmation.")

    def _establish_responder(self) -> None:
        """Execute the server-side mutual HMAC handshake."""

        hello = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._HANDSHAKE_NONCE_SIZE)

        if hello[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_INITIATOR:
            raise config.ConnectionError("Invalid HMAC initiator handshake.")

        initiator_nonce = hello[self._HANDSHAKE_PREFIX_SIZE :]
        responder_nonce = secrets.token_bytes(self._HANDSHAKE_NONCE_SIZE)
        transcript = initiator_nonce + responder_nonce

        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_RESPONDER + responder_nonce + self._tag(self._LABEL_RESPONSE, transcript))

        proof = self._transport.read_exact(self._HANDSHAKE_PREFIX_SIZE + self._TAG_SIZE)

        if proof[: self._HANDSHAKE_PREFIX_SIZE] != self._HANDSHAKE_MAGIC + self._MSG_PROOF:
            raise config.ConnectionError("HMAC initiator authentication failed.")

        if not util.constant_time_equals(proof[self._HANDSHAKE_PREFIX_SIZE :], self._tag(self._LABEL_PROOF, transcript)):
            raise config.ConnectionError("HMAC initiator authentication failed.")

        self._transport.write(self._HANDSHAKE_MAGIC + self._MSG_ACK + self._tag(self._LABEL_ACK, transcript))

    def _tag(self, label: bytes, *parts: bytes) -> bytes:
        """Compute a keyed HMAC-SHA256 digest prefixed by a domain-separation label."""

        return util.compute_hmac_sha256(self._key, label, *parts)

    def _send_label_tag(self, header: bytes, payload: bytes) -> bytes:
        """Calculate the tag for a locally sent frame."""

        return self._tag(self._send_label, header, payload)

    def _take_pending(self, max_bytes: int) -> bytes:
        """Pop up to ``max_bytes`` of verified plaintext from the internal pending buffer."""

        chunk = bytes(self._pending_payload[:max_bytes])
        del self._pending_payload[: len(chunk)]

        return chunk

    def _fail_protocol(self, message: str) -> NoReturn:
        """Close the transport and abort with a protocol-level ``ConnectionError``."""

        self.close()
        raise config.ConnectionError(message)
