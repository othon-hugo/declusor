"""Directional SHA-256 keyed XOR stream encryption transport layer decorator."""

import hashlib
import threading
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

from declusor import config, contract, util

XorRole = Literal["initiator", "responder"]

_LABEL_I2R: Final[bytes] = b"xor-i2r:"
_LABEL_R2I: Final[bytes] = b"xor-r2i:"


class XorTransport(contract.ITransportLayer):
    """Obfuscates a transport byte stream using directional SHA-256 keyed XOR streams.

    Wraps an underlying transport channel via ``ITransportLayer``, deriving
    independent 32-byte keystreams for initiator-to-responder and
    responder-to-initiator traffic so both directions never reuse the same
    keystream at offset zero.
    """

    def __init__(self, transport: contract.ITransport, key: bytes, /, *, role: XorRole = "responder") -> None:
        """Initialize with an underlying transport, pre-shared key, and endpoint role.

        Args:
            transport: The underlying transport channel to decorate.
            key: Non-empty key material used to derive directional stream keys.
            role: Endpoint direction role (``"initiator"`` or ``"responder"``).

        Raises:
            ValueError: If key is empty or role is unsupported.
        """

        super().__init__(transport)
        raw_key = util.validate_non_empty_key(key, label="XOR key")

        if role not in ("initiator", "responder"):
            raise ValueError(f"Unsupported XOR role: {role!r}.")

        i2r_key = hashlib.sha256(_LABEL_I2R + raw_key).digest()
        r2i_key = hashlib.sha256(_LABEL_R2I + raw_key).digest()

        self._role: XorRole = role
        self._write_key = i2r_key if role == "initiator" else r2i_key
        self._read_key = r2i_key if role == "initiator" else i2r_key
        self._write_offset = 0
        self._read_offset = 0
        self._closed = False
        self._state_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._write_lock = threading.Lock()

    def __repr__(self) -> str:
        """Return a safe representation with the obfuscation key redacted."""

        with self._state_lock:
            return f"{type(self).__name__}(role={self._role!r}, key=<redacted>, write_offset={self._write_offset}, read_offset={self._read_offset})"

    @property
    def is_closed(self) -> bool:
        """Return True if this layer or the underlying transport is closed."""

        with self._state_lock:
            if self._closed:
                return True

        return super().is_closed

    @property
    def metadata(self) -> Mapping[str, str]:
        """Return read-only transport metadata including the directional XOR identifier."""

        return MappingProxyType({**super().metadata, "Transport": "xor-sha256-stream"})

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read and decrypt bytes from the underlying transport.

        Returns:
            Decrypted bytes chunk, or empty bytes on EOF.
        """

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        with self._read_lock:
            with self._state_lock:
                if self._closed or self._transport.is_closed:
                    raise config.ConnectionClosed("Cannot read from closed transport.")

                read_key = self._read_key
                read_offset = self._read_offset

            try:
                chunk = self._transport.read(max_bytes)
            except config.ConnectionTimeoutError:
                raise
            except (config.ConnectionClosed, config.ConnectionError):
                self.close()
                raise

            if not chunk:
                return b""

            decrypted = util.xor_bytes(chunk, read_key, offset=read_offset)

            with self._state_lock:
                if self._closed:
                    raise config.ConnectionClosed("Cannot read from closed transport.")

                self._read_offset = (read_offset + len(chunk)) % len(read_key)

            return decrypted

    def write(self, data: bytes, /) -> None:
        """Encrypt and transmit bytes across the underlying transport."""

        with self._write_lock:
            with self._state_lock:
                if self._closed or self._transport.is_closed:
                    raise config.ConnectionClosed("Cannot write to closed transport.")

                if not data:
                    return

                write_key = self._write_key
                write_offset = self._write_offset

            encrypted = util.xor_bytes(data, write_key, offset=write_offset)

            try:
                self._transport.write(encrypted)
            except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
                self.close()
                raise

            with self._state_lock:
                if not self._closed:
                    self._write_offset = (write_offset + len(data)) % len(write_key)

    def close(self) -> None:
        """Mark closed, wipe derived stream keys, and close the underlying transport."""

        with self._state_lock:
            self._closed = True
            self._write_key = b""
            self._read_key = b""

        super().close()
