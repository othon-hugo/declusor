"""Unit tests for structural utility protocols in declusor.util.abstract."""

from declusor import util


class TestBinaryWriterProtocol:
    """Tests verifying runtime_checkable conformance for util.BinaryWriter."""

    def test_binary_writer__object_with_write_binary_data__satisfies_protocol(self) -> None:
        """Any object implementing write_binary_data matches isinstance(..., BinaryWriter)."""

        class BufferWriter:
            """In-memory writer satisfying BinaryWriter."""

            def __init__(self) -> None:
                """Initialize empty byte buffer."""

                self.chunks: list[bytes] = []

            def write_binary_data(self, data: bytes, /) -> None:
                """Append written bytes."""

                self.chunks.append(data)

        writer = BufferWriter()
        assert isinstance(writer, util.BinaryWriter)
        writer.write_binary_data(b"abc")
        assert writer.chunks == [b"abc"]

    def test_binary_writer__object_missing_method__does_not_satisfy_protocol(self) -> None:
        """Objects without write_binary_data do not satisfy BinaryWriter."""

        assert not isinstance(object(), util.BinaryWriter)
