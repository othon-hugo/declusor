"""Tests for the public exports of declusor.transport."""

from declusor import transport


class TestTransportExports:
    """Verify the canonical public transport primitives API."""

    def test_transport_exports__canonical_symbols__are_accessible(self) -> None:
        """Every declared public transport primitive symbol is exported and accessible."""

        expected = [
            "ConnectionClosed",
            "ConnectionError",
            "ConnectionTimeoutError",
            "SocketTransport",
            "TcpListener",
        ]

        assert sorted(transport.__all__) == sorted(expected)
        assert len(transport.__all__) == len(expected)
        for symbol in expected:
            assert symbol in dir(transport), f"declusor.transport is missing export: {symbol}"
            assert not symbol.startswith("_")
