"""Contract conformance tests for the XOR transport extension."""

import pytest
from declusor import contract, testing

from declusor_transport_xor import XorTransportConfig, XorTransportExtension


class TestXorTransportConformance(testing.TransportConformanceTestSuite[XorTransportConfig]):
    """Verify XorTransportExtension conforms to all ITransportExtension invariants."""

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[XorTransportConfig]]:
        """Provide the XorTransportExtension class under test."""

        return XorTransportExtension
