"""Unit tests for immutable capability and compatibility value objects."""

import pytest

from declusor import config, contract


class TestTransportCapabilities:
    """Verify TransportCapabilities construction and fail-fast invariants."""

    def test_init__valid_values__stores_immutable_fields(self) -> None:
        """Accept valid runtime frozenset and boolean flags."""

        caps = contract.TransportCapabilities(
            supported_runtimes=frozenset({"python", "posix_sh"}),
            binary_safe=True,
            supports_socket_upgrade=False,
        )

        assert caps.supported_runtimes == frozenset({"python", "posix_sh"})
        assert caps.binary_safe is True
        assert caps.supports_socket_upgrade is False

    def test_init__empty_runtimes__raises_value_error(self) -> None:
        """Reject empty or whitespace-padded supported_runtimes entries."""

        with pytest.raises(ValueError, match="non-empty frozenset"):
            contract.TransportCapabilities(supported_runtimes=frozenset())

        with pytest.raises(ValueError, match="non-empty frozenset"):
            contract.TransportCapabilities(supported_runtimes=frozenset({" python "}))

    def test_init__non_bool_flags__raises_type_error(self) -> None:
        """Reject non-boolean binary_safe or supports_socket_upgrade flags."""

        with pytest.raises(TypeError, match="binary_safe"):
            contract.TransportCapabilities(supported_runtimes=frozenset({"python"}), binary_safe="yes")  # type: ignore[arg-type]

        with pytest.raises(TypeError, match="supports_socket_upgrade"):
            contract.TransportCapabilities(supported_runtimes=frozenset({"python"}), supports_socket_upgrade=1)  # type: ignore[arg-type]


class TestImplantCapabilities:
    """Verify ImplantCapabilities construction and fail-fast invariants."""

    def test_init__valid_values__stores_immutable_fields(self) -> None:
        """Accept valid runtime, launcher kinds, allowlist, and binary flag."""

        caps = contract.ImplantCapabilities(
            target_runtime="python",
            supported_launcher_kinds=frozenset({config.LauncherKind.STAGED, config.LauncherKind.STAGELESS}),
            supported_transports=frozenset({"tcp", "hmac"}),
            requires_binary_stream=True,
        )

        assert caps.target_runtime == "python"
        assert caps.requires_binary_stream is True
        assert caps.supported_transports == frozenset({"tcp", "hmac"})

    def test_init__empty_runtime_or_launchers__raises_value_error(self) -> None:
        """Reject empty or padded target_runtime, empty launchers, empty allowlist, or padded transports."""

        with pytest.raises(ValueError, match="target_runtime"):
            contract.ImplantCapabilities(
                target_runtime="  ",
                supported_launcher_kinds=frozenset({config.LauncherKind.STAGED}),
            )

        with pytest.raises(ValueError, match="target_runtime"):
            contract.ImplantCapabilities(
                target_runtime=" python ",
                supported_launcher_kinds=frozenset({config.LauncherKind.STAGED}),
            )

        with pytest.raises(ValueError, match="supported_launcher_kinds"):
            contract.ImplantCapabilities(
                target_runtime="python",
                supported_launcher_kinds=frozenset(),
            )

        with pytest.raises(ValueError, match="supported_transports"):
            contract.ImplantCapabilities(
                target_runtime="python",
                supported_launcher_kinds=frozenset({config.LauncherKind.STAGELESS}),
                supported_transports=frozenset(),
            )

        with pytest.raises(ValueError, match="supported_transports"):
            contract.ImplantCapabilities(
                target_runtime="python",
                supported_launcher_kinds=frozenset({config.LauncherKind.STAGELESS}),
                supported_transports=frozenset({" tcp "}),
            )


class TestCompatibilityReport:
    """Verify CompatibilityReport status properties and exception raising."""

    def test_init__padded_names__raises_value_error(self) -> None:
        """Reject leading or trailing whitespace in implant_name and transport_name."""

        with pytest.raises(ValueError, match="implant_name"):
            contract.CompatibilityReport(implant_name=" py_socket ", transport_name="tcp")

        with pytest.raises(ValueError, match="transport_name"):
            contract.CompatibilityReport(implant_name="py_socket", transport_name=" tcp ")

    def test_raise_if_incompatible__compatible_report__is_noop(self) -> None:
        """Do not raise when reasons tuple is empty."""

        report = contract.CompatibilityReport(implant_name="py_socket", transport_name="hmac")
        assert report.is_compatible is True
        report.raise_if_incompatible()

    def test_raise_if_incompatible__incompatible_report__raises_structured_error(self) -> None:
        """Raise IncompatibleSessionError preserving reasons and compatible alternatives."""

        report = contract.CompatibilityReport(
            implant_name="shell_socket",
            transport_name="hmac",
            reasons=("Transport 'hmac' does not support 'posix_sh'.",),
            compatible_transports=("tcp",),
            compatible_implants=("py_socket",),
        )

        assert report.is_compatible is False

        with pytest.raises(config.IncompatibleSessionError) as exc_info:
            report.raise_if_incompatible()

        error = exc_info.value
        assert error.implant_name == "shell_socket"
        assert error.transport_name == "hmac"
        assert error.compatible_transports == ("tcp",)
        assert error.compatible_implants == ("py_socket",)
        assert "Compatible transports for 'shell_socket': 'tcp'." in str(error)
        assert "Compatible implants for 'hmac': 'py_socket'." in str(error)
