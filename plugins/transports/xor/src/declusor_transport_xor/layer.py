"""XOR stream encryption transport layer decorator."""

from declusor import config, contract, util


class XorTransport(contract.ITransportLayer):
    """Obfuscates a transport byte stream using a repeating-key XOR stream cipher.

    Wraps an underlying transport channel via ``ITransportLayer``, intercepting
    ``read()`` and ``write()`` to apply XOR transformation. Maintains
    independent stream offsets for write (egress) and read (ingress) to ensure
    arbitrary TCP segmentations never desynchronize the keystream.
    """

    def __init__(self, transport: contract.ITransport, key: bytes, /) -> None:
        """Initialize with an underlying transport and repeating encryption key.

        Args:
            transport: The underlying transport channel to decorate.
            key: Non-empty repeating XOR key.

        Raises:
            ValueError: If key is empty.
        """

        super().__init__(transport)
        self._key = util.validate_non_empty_key(key, label="XOR key")
        self._write_offset = 0
        self._read_offset = 0

    def __repr__(self) -> str:
        """Return a safe representation with the obfuscation key redacted."""

        return f"{type(self).__name__}(key=<redacted>, write_offset={self._write_offset}, read_offset={self._read_offset})"

    def read(self, max_bytes: int = config.DEFAULT_BUFFER_SIZE, /) -> bytes:
        """Read and decrypt bytes from the underlying transport.

        Returns:
            Decrypted bytes chunk, or empty bytes on EOF.
        """

        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise TypeError(f"max_bytes must be an integer, got {type(max_bytes).__name__}.")

        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, got {max_bytes}.")

        chunk = self._transport.read(max_bytes)

        if not chunk:
            return b""

        decrypted = util.xor_bytes(chunk, self._key, offset=self._read_offset)
        self._read_offset = (self._read_offset + len(chunk)) % len(self._key)

        return decrypted

    def write(self, data: bytes, /) -> None:
        """Encrypt and transmit bytes across the underlying transport."""

        if self.is_closed:
            raise config.ConnectionClosed("Cannot write to closed transport.")

        if not data:
            return

        encrypted = util.xor_bytes(data, self._key, offset=self._write_offset)
        try:
            self._transport.write(encrypted)
        except (config.ConnectionTimeoutError, config.ConnectionClosed, config.ConnectionError):
            self.close()
            raise
        self._write_offset = (self._write_offset + len(data)) % len(self._key)
