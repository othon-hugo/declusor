"""Unit tests for the shared IExtension base contract."""

import pytest

from declusor import config, contract


class TestIExtension:
    """Verify IExtension common metadata, ABI version, and inheritance hierarchy."""

    def test_iextension__direct_instantiation__raises_type_error(self) -> None:
        """Verify IExtension cannot be instantiated directly."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IExtension()  # type: ignore[abstract]

    def test_iextension__defaults_and_abstract_methods__match_contract_spec(self) -> None:
        """Verify IExtension exposes contract_api_version and expected metadata/abstract methods."""

        assert contract.IExtension.contract_api_version == config.CONTRACT_API_VERSION
        assert contract.IExtension.name == ""
        assert contract.IExtension.description == ""
        assert contract.IExtension.version == "1.0.0"
        assert contract.IExtension.author == ""
        assert contract.IExtension.__abstractmethods__ == frozenset(
            {
                "capabilities",
                "configure_parser",
                "extract_options",
            }
        )

    def test_iextension__subclasses__include_implant_and_transport_extensions(self) -> None:
        """Verify both IImplantExtension and ITransportExtension inherit from IExtension."""

        assert issubclass(contract.IImplantExtension, contract.IExtension)
        assert issubclass(contract.ITransportExtension, contract.IExtension)
