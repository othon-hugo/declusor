"""Unit tests for DeclusorParser argument types and validators in declusor.core.parser."""

from pathlib import Path

import pytest

from declusor import config, core


class TestDeclusorParserHostAndPort:
    """Tests verifying DeclusorParser.Host and Port argument type validation."""

    def test_host__valid_and_empty__validates_non_empty(self) -> None:
        """Valid host returns Host instance; empty string raises ValueError."""

        host = core.DeclusorParser.Host("127.0.0.1")
        assert host == "127.0.0.1"
        assert isinstance(host, core.DeclusorParser.Host)

        with pytest.raises(ValueError, match="host cannot be empty"):
            core.DeclusorParser.Host("")

    def test_port__valid_and_out_of_range__validates_tcp_bounds(self) -> None:
        """Valid ports (0-65535) succeed; out-of-range or non-numeric fail."""

        assert core.DeclusorParser.Port(0) == 0
        assert core.DeclusorParser.Port("9000") == 9000
        assert core.DeclusorParser.Port(65535) == 65535

        with pytest.raises(ValueError, match="port must be between 0 and 65535"):
            core.DeclusorParser.Port(-1)
        with pytest.raises(ValueError, match="port must be between 0 and 65535"):
            core.DeclusorParser.Port(65536)
        with pytest.raises(ValueError, match="port must be an integer between 0 and 65535"):
            core.DeclusorParser.Port("invalid_port")
        with pytest.raises(TypeError, match="got bool"):
            core.DeclusorParser.Port(True)
        with pytest.raises(TypeError, match="got float"):
            core.DeclusorParser.Port(4444.5)  # type: ignore[arg-type]


class TestDeclusorParserExtensionSelectors:
    """Tests verifying Implant, Transport, ImplantDir, TransportDir, and AssetsDir argument definitions."""

    def test_implant__valid_and_empty__validates_and_exposes_flags(self) -> None:
        """Implant validates non-empty names and exposes -i/--implant."""

        implant = core.DeclusorParser.Implant("py_socket")
        assert implant == "py_socket"
        assert core.DeclusorParser.Implant.arg_name == "implant"
        assert core.DeclusorParser.Implant.arg_flags == ("-i", "--implant")

        with pytest.raises(ValueError, match="implant cannot be empty"):
            core.DeclusorParser.Implant("   ")

    def test_transport__valid_and_empty__validates_and_exposes_flags(self) -> None:
        """Transport validates non-empty names and exposes -t/--transport."""

        tx = core.DeclusorParser.Transport("xor")
        assert tx == "xor"
        assert core.DeclusorParser.Transport.arg_name == "transport"
        assert core.DeclusorParser.Transport.arg_flags == ("-t", "--transport")

        with pytest.raises(ValueError, match="transport cannot be empty"):
            core.DeclusorParser.Transport("")

    def test_directory_arg_types__valid_and_empty__validate_paths_and_flags(self) -> None:
        """AssetsDir, ImplantDir, and TransportDir validate non-empty paths."""

        assert isinstance(core.DeclusorParser.AssetsDir("/tmp/assets"), Path)
        assert core.DeclusorParser.ImplantDir.arg_flags == ("--implant-dir",)
        assert core.DeclusorParser.TransportDir.arg_flags == ("--transport-dir",)

        with pytest.raises(ValueError, match="assets directory cannot be empty"):
            core.DeclusorParser.AssetsDir("  ")
        with pytest.raises(ValueError, match="implant directory cannot be empty"):
            core.DeclusorParser.ImplantDir("")
        with pytest.raises(ValueError, match="transport directory cannot be empty"):
            core.DeclusorParser.TransportDir("")
        with pytest.raises(ValueError, match="null bytes"):
            core.DeclusorParser.AssetsDir("/tmp/bad\x00dir")
        with pytest.raises(ValueError, match="control characters"):
            core.DeclusorParser.ImplantDir("/tmp/bad\ndir")


class TestDeclusorParserOperationalOptions:
    """Tests verifying Timeout, ExecutionMode, LauncherKind, LauncherOutput, and LauncherWrapper."""

    def test_timeout__positive_and_invalid__validates_strictly_positive(self) -> None:
        """Timeout accepts positive floats and rejects zero, negative, or non-numeric values."""

        assert core.DeclusorParser.Timeout("5.5") == 5.5
        assert core.DeclusorParser.Timeout.arg_flags == ("-T", "--timeout")

        with pytest.raises(ValueError, match="must be positive"):
            core.DeclusorParser.Timeout(0)
        with pytest.raises(ValueError, match="must be positive"):
            core.DeclusorParser.Timeout(-1.5)
        with pytest.raises(ValueError, match="invalid timeout"):
            core.DeclusorParser.Timeout("abc")
        with pytest.raises(ValueError, match="invalid timeout"):
            core.DeclusorParser.Timeout(True)

    def test_execution_mode_and_launcher_kind__normalize_case(self) -> None:
        """ExecutionMode and LauncherKind normalize case-insensitive inputs."""

        assert core.DeclusorParser.ExecutionMode("CLI") == config.ExecutionMode.CLI.value
        assert core.DeclusorParser.LauncherKind("STAGELESS") == config.LauncherKind.STAGELESS.value

        with pytest.raises(ValueError):
            core.DeclusorParser.ExecutionMode("invalid")
        with pytest.raises(ValueError):
            core.DeclusorParser.LauncherKind("invalid")

    def test_launcher_output__modes_and_file_destination__parses_correctly(self) -> None:
        """LauncherOutput accepts terminal, silent, clipboard, and file:<path>."""

        assert core.DeclusorParser.parse_launcher_output("terminal") == (config.LauncherOutputMode.TERMINAL, None)
        assert core.DeclusorParser.parse_launcher_output("silent") == (config.LauncherOutputMode.SILENT, None)
        assert core.DeclusorParser.parse_launcher_output("clipboard") == (config.LauncherOutputMode.CLIPBOARD, None)
        assert core.DeclusorParser.parse_launcher_output("file:/tmp/out.sh") == (
            config.LauncherOutputMode.FILE,
            Path("/tmp/out.sh"),
        )
        assert "file:/tmp/out.sh" in core.DeclusorParser.LauncherOutput.arg_choices
        assert "file:<path>" in tuple(core.DeclusorParser.LauncherOutput.arg_choices)
        assert "file" not in core.DeclusorParser.LauncherOutput.arg_choices
        assert "file:<path>" not in core.DeclusorParser.LauncherOutput.arg_choices
        assert "file:   " not in core.DeclusorParser.LauncherOutput.arg_choices
        assert "file:/tmp/bad\x00.sh" not in core.DeclusorParser.LauncherOutput.arg_choices

        with pytest.raises(ValueError, match="replace '<path>'"):
            core.DeclusorParser.parse_launcher_output("file:<path>")
        with pytest.raises(ValueError):
            core.DeclusorParser.parse_launcher_output("file:")
        with pytest.raises(ValueError, match="null bytes"):
            core.DeclusorParser.parse_launcher_output("file:/tmp/bad\x00.sh")
        with pytest.raises(ValueError):
            core.DeclusorParser.parse_launcher_output("unknown")

    def test_launcher_wrapper__non_empty_and_empty__validates(self) -> None:
        """LauncherWrapper accepts non-empty template strings and rejects empty strings."""

        assert core.DeclusorParser.LauncherWrapper("bash -c '$DECLUSOR_SCRIPT'") == "bash -c '$DECLUSOR_SCRIPT'"

        with pytest.raises(ValueError, match="launcher wrapper cannot be empty"):
            core.DeclusorParser.LauncherWrapper("")
        with pytest.raises(ValueError, match="launcher wrapper cannot be empty"):
            core.DeclusorParser.LauncherWrapper("   \t ")
