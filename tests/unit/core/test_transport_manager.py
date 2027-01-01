"""Unit tests for TransportManager validation barriers and multi-tier discovery."""

from pathlib import Path

import pytest

from declusor import config, contract, core, testing


class TestTransportManagerValidation:
    """Verify TransportManager contract validation barrier rejects malformed candidates."""

    def test_validate_transport__non_class__raises_transport_validation_error(self) -> None:
        """Reject non-class transport candidates."""

        manager = core.TransportManager()
        with pytest.raises(config.TransportValidationError, match="must be a class"):
            manager.validate_transport("not_a_class")  # type: ignore[arg-type]

    def test_validate_transport__non_subclass__raises_transport_validation_error(self) -> None:
        """Reject classes not subclassing ITransportExtension."""

        class _NotATransport:
            name = "bad"

        manager = core.TransportManager()
        with pytest.raises(config.TransportValidationError, match="must implement 'ITransportExtension'"):
            manager.validate_transport(_NotATransport)

    def test_validate_transport__empty_name__raises_transport_validation_error(self) -> None:
        """Reject transport classes with empty or whitespace names."""

        class _UnnamedTransport(testing.DummyTransportExtension):
            name = "   "

        manager = core.TransportManager()
        with pytest.raises(config.TransportValidationError, match="non-empty string 'name'"):
            manager.validate_transport(_UnnamedTransport)

    def test_validate_transport__empty_supported_runtimes__raises_transport_validation_error(self) -> None:
        """Reject transport classes declaring empty supported_runtimes."""

        class _NoRuntimesTransport(testing.DummyTransportExtension):
            name = "no_runtimes"
            supported_runtimes = frozenset()

        manager = core.TransportManager()
        with pytest.raises(config.TransportValidationError, match="supported_runtimes"):
            manager.validate_transport(_NoRuntimesTransport)

    def test_validate_transport__abstract_subclass__raises_transport_validation_error(self) -> None:
        """Reject incomplete abstract subclasses of ITransportExtension."""

        class _IncompleteTransport(contract.ITransportExtension[testing.DummyTransportConfig]):
            name = "incomplete"
            options_type = testing.DummyTransportConfig
            supported_runtimes = frozenset({"python"})

        manager = core.TransportManager()
        with pytest.raises(config.TransportValidationError, match="unimplemented abstract methods"):
            manager.validate_transport(_IncompleteTransport)


class TestTransportManagerDiscovery:
    """Verify TransportManager entry-point, directory, and precedence discovery."""

    def test_load_from_entry_points__valid_and_invalid__loads_valid_and_warns_on_invalid(self) -> None:
        """Valid entry points register cleanly while invalid ones emit DeclusorWarning."""

        class _EntryTransport(testing.DummyTransportExtension):
            name = "ep_custom"

        class _InvalidCandidate:
            name = "broken"

        def loader(*, group: str) -> list[contract.IEntryPoint[contract.TransportExtensionType]]:
            assert group == config.TRANSPORT_ENTRY_POINT_GROUP
            return [
                testing.DummyEntryPoint(name="ep_custom", target=_EntryTransport),
                testing.DummyEntryPoint(name="broken", target=_InvalidCandidate),  # type: ignore[arg-type]
            ]

        manager = core.TransportManager()
        with pytest.warns(config.DeclusorWarning):
            loaded = manager.load_from_entry_points(entry_points_loader=loader)

        assert loaded == ["ep_custom"]
        assert manager.get("ep_custom") is _EntryTransport
        assert manager.get_source("ep_custom") == "entry_point:ep_custom"

    def test_load_from_directory__valid_dropin__registers_transport(self, tmp_path: Path) -> None:
        """Discover and register a valid drop-in transport file from a directory."""

        pkg_dir = tmp_path / "custom_tx"
        pkg_dir.mkdir()
        (pkg_dir / "transport.py").write_text(
            "from declusor import testing\nclass DropinTx(testing.DummyTransportExtension):\n    name = 'dropin_tx'\n",
            encoding="utf-8",
        )

        manager = core.TransportManager()
        loaded = manager.load_from_directory(tmp_path, source_label="custom")

        assert loaded == ["dropin_tx"]
        assert manager.get_source("dropin_tx") == "custom:custom_tx"

    def test_load_from_entry_points__intra_tier_duplicate__warns_and_keeps_first(self) -> None:
        """Duplicate entry points in the same tier emit DeclusorWarning and preserve the first registration."""

        class _FirstTx(testing.DummyTransportExtension):
            name = "dup_tx"
            description = "first"

        class _SecondTx(testing.DummyTransportExtension):
            name = "dup_tx"
            description = "second"

        def loader(*, group: str) -> list[contract.IEntryPoint[contract.TransportExtensionType]]:
            return [
                testing.DummyEntryPoint(name="ep_one", target=_FirstTx),
                testing.DummyEntryPoint(name="ep_two", target=_SecondTx),
            ]

        manager = core.TransportManager()
        with pytest.warns(config.DeclusorWarning, match="Duplicate"):
            loaded = manager.load_from_entry_points(entry_points_loader=loader)

        assert loaded == ["dup_tx"]
        assert manager.get("dup_tx") is _FirstTx
        assert manager.get_source("dup_tx") == "entry_point:ep_one"
