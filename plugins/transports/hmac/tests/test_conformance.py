"""Contract conformance tests for the HMAC transport extension."""

import pytest
from declusor import contract, testing

from declusor_transport_hmac import HmacTransportConfig, HmacTransportExtension


class TestHmacTransportConformance(testing.TransportConformanceTestSuite[HmacTransportConfig]):
    """Verify HmacTransportExtension conforms to all ITransportExtension invariants."""

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[HmacTransportConfig]]:
        """Provide the HmacTransportExtension class under test."""

        return HmacTransportExtension
