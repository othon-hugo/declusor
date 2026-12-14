"""Unit tests verifying ImplantConformanceTestSuite and TransportConformanceTestSuite behavior."""

from pathlib import Path

import pytest

from declusor import contract, testing


class TestImplantConformanceHarness:
    """Verify behavior of the implant conformance validation harness."""

    def test_assert_conforms_to_implant_with_dummy_implant(self) -> None:
        """Ensure DummyImplant satisfies all conformance invariants."""

        testing.assert_conforms_to_implant(testing.DummyImplant)

    def test_assert_conforms_to_implant_with_tmp_path(self, tmp_path: Path) -> None:
        """Ensure conformance validation creates stagers and validates filesystem structure."""

        testing.assert_conforms_to_implant(testing.DummyImplant, tmp_path=tmp_path)

    def test_rejection_of_invalid_implant_class(self) -> None:
        """Ensure conformance verification raises AssertionError when passed an invalid implant class."""

        class InvalidImplant:
            pass

        with pytest.raises(AssertionError, match="must subclass contract.IImplantExtension"):
            testing.assert_conforms_to_implant(InvalidImplant)  # type: ignore[arg-type]


class TestTransportConformanceHarness:
    """Verify behavior of the transport conformance validation harness."""

    def test_assert_conforms_to_transport_with_dummy_transport_extension(self) -> None:
        """Ensure DummyTransportExtension satisfies all transport conformance invariants."""

        testing.assert_conforms_to_transport(testing.DummyTransportExtension)

    def test_rejection_of_invalid_transport_class(self) -> None:
        """Ensure conformance verification raises AssertionError when passed an invalid transport class."""

        class InvalidTransport:
            pass

        with pytest.raises(AssertionError, match="must subclass contract.ITransportExtension"):
            testing.assert_conforms_to_transport(InvalidTransport)  # type: ignore[arg-type]


class TestDummyImplantConformanceSuite(testing.ImplantConformanceTestSuite[testing.DummyImplantConfig]):
    """Verify standard implant conformance test suite inheritance using DummyImplant."""

    @pytest.fixture
    def implant_class(self) -> type[contract.IImplantExtension[testing.DummyImplantConfig]]:
        """Provide DummyImplant class for conformance suite execution."""

        return testing.DummyImplant


class TestDummyTransportConformanceSuite(testing.TransportConformanceTestSuite[testing.DummyTransportConfig]):
    """Verify standard transport conformance test suite inheritance using DummyTransportExtension."""

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[testing.DummyTransportConfig]]:
        """Provide DummyTransportExtension class for conformance suite execution."""

        return testing.DummyTransportExtension
