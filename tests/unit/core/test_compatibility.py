"""Unit tests for unified M x N compatibility evaluation and alternative discovery."""

import pytest

from declusor import config, core, testing

_ShellImplant = testing.make_dummy_implant("shell_test", target_runtime=config.TargetRuntime.BASH.value)
_BinaryImplant = testing.make_dummy_implant(
    "binary_test",
    target_runtime=config.TargetRuntime.PYTHON.value,
    requires_binary_stream=True,
)
_TextOnlyTransport = testing.make_dummy_transport(
    "text_only",
    supported_runtimes=frozenset({config.TargetRuntime.PYTHON.value}),
    binary_safe=False,
    supports_socket_upgrade=False,
)
_PosixTransport = testing.make_dummy_transport(
    "posix_ok",
    supported_runtimes=frozenset({config.TargetRuntime.PYTHON.value, config.TargetRuntime.BASH.value}),
)
_PythonOnlyTransport = testing.make_dummy_transport(
    "py_only",
    supported_runtimes=frozenset({config.TargetRuntime.PYTHON.value}),
)


class TestSessionCompatibilityEvaluation:
    """Verify evaluate_session_compatibility, ensure_session_compatibility, and suggestions."""

    def test_evaluate__compatible_pair__returns_compatible_report(self) -> None:
        """Accept compatible implant, transport, and launcher kind."""

        report = core.evaluate_session_compatibility(
            _ShellImplant,
            _PosixTransport,
            launcher_kind=config.LauncherKind.STAGED,
        )

        assert report.is_compatible is True
        assert report.reasons == ()

    def test_evaluate__runtime_mismatch__populates_reasons_and_alternatives(self) -> None:
        """Report runtime mismatch and compute compatible transports and implants from managers."""

        implant_mgr = core.ImplantManager()
        implant_mgr.register(_ShellImplant)
        implant_mgr.register(_BinaryImplant)

        transport_mgr = core.TransportManager()
        transport_mgr.register(_PosixTransport)
        transport_mgr.register(_PythonOnlyTransport)

        report = core.evaluate_session_compatibility(
            _ShellImplant,
            _PythonOnlyTransport,
            launcher_kind=config.LauncherKind.STAGED,
            implant_manager=implant_mgr,
            transport_manager=transport_mgr,
        )

        assert report.is_compatible is False
        assert len(report.reasons) == 1
        assert "bash" in report.reasons[0]
        assert report.compatible_transports == ("posix_ok",)
        assert report.compatible_implants == ("binary_test",)
        with pytest.raises(config.IncompatibleSessionError, match=r"Try '-t posix_ok' or '-i binary_test'\."):
            report.raise_if_incompatible()

    def test_ensure__binary_and_staged_incompatibilities__collects_all_reasons(self) -> None:
        """Raise IncompatibleSessionError aggregating both binary-stream and staged-upgrade violations."""

        with pytest.raises(config.IncompatibleSessionError) as exc_info:
            core.ensure_session_compatibility(
                _BinaryImplant,
                _TextOnlyTransport,
                launcher_kind=config.LauncherKind.STAGED,
            )

        assert len(exc_info.value.reasons) == 2
        assert "binary-safe" in str(exc_info.value)
        assert "socket upgrade" in str(exc_info.value)

    def test_find_compatible__filters_registries_by_capabilities(self) -> None:
        """Return only compatible extension names from registries."""

        implant_mgr = core.ImplantManager()
        implant_mgr.register(_ShellImplant)
        implant_mgr.register(_BinaryImplant)

        transport_mgr = core.TransportManager()
        transport_mgr.register(_PosixTransport)
        transport_mgr.register(_PythonOnlyTransport)
        transport_mgr.register(_TextOnlyTransport)

        assert core.find_compatible_transports(_BinaryImplant, transport_mgr, launcher_kind=config.LauncherKind.STAGED) == (
            "posix_ok",
            "py_only",
        )
        assert core.find_compatible_implants(_PosixTransport, implant_mgr) == ("binary_test", "shell_test")

    def test_evaluate__explicit_supported_transports_allowlist__enforced(self) -> None:
        """Implant declaring explicit supported_transports rejects transports outside the allowlist."""

        class _RestrictedImplant(testing.DummyImplant):
            name = "restricted"
            supported_transports = frozenset({"only_this"})

        report = core.evaluate_session_compatibility(_RestrictedImplant, testing.DummyTransportExtension)
        assert report.is_compatible is False
        assert any("does not support transport" in reason for reason in report.reasons)

    def test_evaluate__staged_only_implant_with_non_upgradeable_transport__incompatible_even_without_launcher_kind(self) -> None:
        """When launcher_kind is None, STAGED-only implant paired with non-upgradeable transport is incompatible."""

        staged_only = testing.make_dummy_implant(
            "staged_only",
            supported_launcher_kinds=frozenset({config.LauncherKind.STAGED}),
        )
        no_upgrade = testing.make_dummy_transport(
            "no_upgrade",
            supported_runtimes=frozenset({config.TargetRuntime.PYTHON.value}),
            supports_socket_upgrade=False,
        )

        report_none = core.evaluate_session_compatibility(staged_only, no_upgrade, launcher_kind=None)
        assert report_none.is_compatible is False
        assert any("only supports staged delivery" in reason for reason in report_none.reasons)

        report_staged = core.evaluate_session_compatibility(staged_only, no_upgrade, launcher_kind=config.LauncherKind.STAGED)
        assert report_staged.is_compatible is False
        assert all("-K stageless" not in reason for reason in report_staged.reasons)

    def test_evaluate__dual_launcher_implant_with_non_upgradeable_transport_in_staged__suggests_stageless(self) -> None:
        """Staged incompatibility includes '-K stageless' hint only when implant supports STAGELESS."""

        dual = testing.make_dummy_implant(
            "dual_imp",
            supported_launcher_kinds=frozenset({config.LauncherKind.STAGED, config.LauncherKind.STAGELESS}),
        )
        no_upgrade = testing.make_dummy_transport(
            "no_upgrade_tx",
            supported_runtimes=frozenset({config.TargetRuntime.PYTHON.value}),
            supports_socket_upgrade=False,
        )

        report = core.evaluate_session_compatibility(dual, no_upgrade, launcher_kind=config.LauncherKind.STAGED)
        assert report.is_compatible is False
        assert any("use '-K stageless' instead" in reason for reason in report.reasons)
