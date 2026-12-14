"""Contract conformance tests for the plain TCP transport extension."""

import pytest
from declusor import contract, testing

from declusor_transport_tcp import TcpTransportConfig, TcpTransportExtension


class TestTcpTransportConformance(testing.TransportConformanceTestSuite[TcpTransportConfig]):
    """Verify TcpTransportExtension conforms to all ITransportExtension invariants."""

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[TcpTransportConfig]]:
        """Provide the TcpTransportExtension class under test."""

        return TcpTransportExtension
