"""Unit tests for TransportManager validation barriers, multi-tier discovery, and compatibility."""

from dataclasses import dataclass
from pathlib import Path

import pytest

from declusor import config, contract, core, testing


@dataclass(frozen=True)
class _FakeTransportEntryPoint:
    """Minimal IEntryPoint double for TransportManager unit tests."""

    name: str
    target: object

    def load(self) -> contract.TransportExtensionType:
        return self.target  # type: ignore[return-value]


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

    def test_validate_transport__empty_supported_target_runtimes__raises_transport_validation_error(self) -> None:
        """Reject transport classes declaring empty supported_target_runtimes."""

        class _NoRuntimesTransport(testing.DummyTransportExtension):
            name = "no_runtimes"
            supported_target_runtimes = frozenset()

        manager = core.TransportManager()
        with pytest.raises(config.TransportValidationError, match="supported_target_runtimes"):
            manager.validate_transport(_NoRuntimesTransport)

    def test_validate_transport__abstract_subclass__raises_transport_validation_error(self) -> None:
        """Reject incomplete abstract subclasses of ITransportExtension."""

        class _IncompleteTransport(contract.ITransportExtension[testing.DummyTransportConfig]):
            name = "incomplete"
            options_type = testing.DummyTransportConfig
            supported_target_runtimes = frozenset({"python"})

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
                _FakeTransportEntryPoint(name="ep_custom", target=_EntryTransport),
                _FakeTransportEntryPoint(name="broken", target=_InvalidCandidate),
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


class TestSessionCompatibility:
    """Verify M x N compatibility checks between implants and transports."""

    def test_evaluate_session_compatibility__matching_runtime__is_compatible(self) -> None:
        """Compatible implant and transport produce a compatible report."""

        report = core.evaluate_session_compatibility(testing.DummyImplant, testing.DummyTransportExtension)
        assert report.is_compatible is True

    def test_evaluate_session_compatibility__mismatched_target_runtime__returns_reason(self) -> None:
        """Incompatible target_runtime returns a descriptive reason."""

        class _PosixOnlyTx(testing.DummyTransportExtension):
            name = "posix_only"
            supported_target_runtimes = frozenset({config.TargetRuntime.POSIX_SH.value})

        report = core.evaluate_session_compatibility(testing.DummyImplant, _PosixOnlyTx)
        assert report.is_compatible is False
        assert any("does not support implant" in reason for reason in report.reasons)

    def test_evaluate_session_compatibility__explicit_supported_transports_allowlist__enforced(self) -> None:
        """Implant declaring explicit supported_transports rejects transports outside the allowlist."""

        class _RestrictedImplant(testing.DummyImplant):
            name = "restricted"
            supported_transports = frozenset({"only_this"})

        report = core.evaluate_session_compatibility(_RestrictedImplant, testing.DummyTransportExtension)
        assert report.is_compatible is False
        assert any("does not support transport" in reason for reason in report.reasons)
